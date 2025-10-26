"""This file and its contents are licensed under the Apache License 2.0. Please see the included NOTICE for copyright information and LICENSE for a copy of the license.
"""
import logging

import drf_yasg.openapi as openapi
from core.feature_flags import flag_set
from core.mixins import GetParentObjectMixin
from core.permissions import ViewClassPermission, all_permissions
from core.utils.common import DjangoFilterDescriptionInspector
from core.utils.params import bool_from_request
from data_manager.api import TaskListAPI as DMTaskListAPI
from data_manager.functions import evaluate_predictions
from data_manager.models import PrepareParams
from data_manager.serializers import DataManagerTaskSerializer
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.decorators import method_decorator
from django_filters.rest_framework import DjangoFilterBackend
from drf_yasg.utils import no_body, swagger_auto_schema
from projects.functions.stream_history import fill_history_annotation
from projects.models import Project
from projects.api import ProjectListPagination
from rest_framework import generics, viewsets, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from tasks.models import Annotation, AnnotationDraft, Prediction, Task
from tasks.openapi_schema import (
    annotation_request_schema,
    annotation_response_example,
    dm_task_response_example,
    prediction_request_schema,
    prediction_response_example,
    task_request_schema,
    task_response_example,
)
from tasks.serializers import (
    AnnotationDraftSerializer,
    AnnotationSerializer,
    AnnotatorTaskSerializer,
    AssignableProjectSerializer,
    AssignableTaskSerializer,
    PredictionSerializer,
    TaskSerializer,
    TaskSimpleSerializer,
)
from webhooks.models import WebhookAction
from webhooks.utils import (
    api_webhook,
    api_webhook_for_delete,
    emit_webhooks_for_instance,
)
from organizations.models import OrganizationMember

logger = logging.getLogger(__name__)


@method_decorator(
    name='get',
    decorator=swagger_auto_schema(
        tags=['Tasks'],
        x_fern_sdk_group_name='tasks',
        x_fern_sdk_method_name='list_assignable',
        x_fern_audiences=['public'],
        operation_summary='Get assignable tasks list',
        operation_description="""
    Retrieve a list of tasks from all projects in the organization that can be assigned to different projects.
    This endpoint is used for task assignment functionality.
    """,
        manual_parameters=[
            openapi.Parameter(
                name='page',
                type=openapi.TYPE_INTEGER,
                in_=openapi.IN_QUERY,
                description='Page number for pagination',
            ),
            openapi.Parameter(
                name='page_size',
                type=openapi.TYPE_INTEGER,
                in_=openapi.IN_QUERY,
                description='Number of tasks per page',
                default=50,
            ),
            openapi.Parameter(
                name='search',
                type=openapi.TYPE_STRING,
                in_=openapi.IN_QUERY,
                description='Search tasks by content',
            ),
            openapi.Parameter(
                name='project_exclude',
                type=openapi.TYPE_INTEGER,
                in_=openapi.IN_QUERY,
                description='Exclude tasks from specific project',
            ),
        ],
        responses={
            '200': openapi.Response(
                description='Assignable tasks list',
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        'count': openapi.Schema(description='Total number of tasks', type=openapi.TYPE_INTEGER),
                        'next': openapi.Schema(description='Next page URL', type=openapi.TYPE_STRING),
                        'previous': openapi.Schema(description='Previous page URL', type=openapi.TYPE_STRING),
                        'results': openapi.Schema(
                            description='List of tasks',
                            type=openapi.TYPE_ARRAY,
                            items=openapi.Schema(
                                description='Task object',
                                type=openapi.TYPE_OBJECT,
                            ),
                        ),
                    },
                ),
            )
        },
    ),
)
class AssignableTasksAPI(generics.ListAPIView):
    """
    API endpoint for getting assignable tasks from all projects in the organization.
    """
    serializer_class = TaskSimpleSerializer
    permission_required = ViewClassPermission(
        GET=all_permissions.tasks_view,
    )
    pagination_class = ProjectListPagination

    def check_role_permission(self, request):
        """检查用户角色权限，只有owner和admin可以访问"""
        try:
            member = OrganizationMember.objects.get(
                user=request.user,
                organization=request.user.active_organization,
                deleted_at__isnull=True
            )
            if member.role not in [OrganizationMember.ROLE_OWNER, OrganizationMember.ROLE_ADMIN]:
                raise PermissionDenied('只有组织的管理员或所有者才能访问任务分配功能')
        except OrganizationMember.DoesNotExist:
            raise PermissionDenied('您不是当前组织的成员')

    def get(self, request, *args, **kwargs):
        # 检查角色权限
        self.check_role_permission(request)
        return super().get(request, *args, **kwargs)

    def list(self, request, *args, **kwargs):
        """
        Get assignable tasks from all projects in the organization.
        """
        # Get query parameters
        page = int(request.query_params.get('page', 1))
        page_size = int(request.query_params.get('page_size', 50))
        search = request.query_params.get('search', '')
        project_exclude = request.query_params.get('project_exclude')
        project_id = request.query_params.get('project')

        logger.info(f"AssignableTasksAPI: User {request.user} requesting assignable tasks")
        logger.info(f"AssignableTasksAPI: page={page}, page_size={page_size}, search='{search}', project_exclude={project_exclude}, project_id={project_id}")

        # Build base queryset
        queryset = Task.objects.filter(
            project__organization=request.user.active_organization
        ).select_related('project')

        # Apply project filter if specified
        if project_id:
            try:
                project_id = int(project_id)
                queryset = queryset.filter(project_id=project_id)
                logger.info(f"AssignableTasksAPI: Filtered by project {project_id}")
            except ValueError:
                logger.warning(f"AssignableTasksAPI: Invalid project_id value: {project_id}")
        
        # Apply project exclusion filter
        if project_exclude:
            try:
                project_exclude_id = int(project_exclude)
                queryset = queryset.exclude(project_id=project_exclude_id)
                logger.info(f"AssignableTasksAPI: Excluded project {project_exclude_id}")
            except ValueError:
                logger.warning(f"AssignableTasksAPI: Invalid project_exclude value: {project_exclude}")

        # Apply search filter
        if search:
            # Search in task data (assuming JSON field)
            queryset = queryset.filter(data__icontains=search)
            logger.info(f"AssignableTasksAPI: Applied search filter: '{search}'")

        # Order by creation date (newest first)
        queryset = queryset.order_by('-created_at')

        # Apply pagination
        paginator = self.pagination_class()
        paginated_queryset = paginator.paginate_queryset(queryset, request)

        # Serialize the data
        serializer = self.get_serializer(paginated_queryset, many=True)
        
        logger.info(f"AssignableTasksAPI: Returning {len(serializer.data)} tasks")
        return Response(serializer.data)


@method_decorator(
    name='post',
    decorator=swagger_auto_schema(
        tags=['Tasks'],
        x_fern_sdk_group_name='tasks',
        x_fern_sdk_method_name='assign',
        x_fern_audiences=['public'],
        operation_summary='Assign tasks to project',
        operation_description="""
    Assign selected tasks to a target project. This moves or copies tasks from their 
    current projects to the target project.
    """,
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=['task_ids', 'target_project_id'],
            properties={
                'task_ids': openapi.Schema(
                    type=openapi.TYPE_ARRAY,
                    items=openapi.Schema(type=openapi.TYPE_INTEGER),
                    description='List of task IDs to assign'
                ),
                'target_project_id': openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description='Target project ID to assign tasks to'
                ),
                'copy_mode': openapi.Schema(
                    type=openapi.TYPE_BOOLEAN,
                    default=False,
                    description='If true, copy tasks instead of moving them'
                ),
            }
        ),
        responses={
            '200': openapi.Response(
                description='Tasks assigned successfully',
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        'success': openapi.Schema(type=openapi.TYPE_BOOLEAN),
                        'message': openapi.Schema(type=openapi.TYPE_STRING),
                        'assigned_count': openapi.Schema(type=openapi.TYPE_INTEGER),
                        'assigned_tasks': openapi.Schema(
                            type=openapi.TYPE_ARRAY,
                            items=openapi.Schema(type=openapi.TYPE_INTEGER)
                        ),
                    }
                )
            ),
            '400': openapi.Response(description='Invalid request data'),
            '403': openapi.Response(description='Permission denied'),
            '404': openapi.Response(description='Project or tasks not found'),
        },
    ),
)
class TaskAssignmentAPI(generics.GenericAPIView):
    """
    API endpoint for assigning tasks to projects.
    """
    permission_required = ViewClassPermission(
        POST=all_permissions.tasks_change,
    )

    def post(self, request, *args, **kwargs):
        """
        Assign selected tasks to a target project.
        """
        task_ids = request.data.get('task_ids', [])
        target_project_id = request.data.get('target_project_id')
        copy_mode = request.data.get('copy_mode', False)

        logger.info(f"TaskAssignmentAPI: User {request.user} starting task assignment")
        logger.info(f"TaskAssignmentAPI: task_ids={task_ids}, target_project_id={target_project_id}, copy_mode={copy_mode}")

        # Validate input
        if not task_ids:
            logger.warning("TaskAssignmentAPI: No task_ids provided")
            return Response(
                {'error': 'task_ids is required and must not be empty'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if not target_project_id:
            logger.warning("TaskAssignmentAPI: No target_project_id provided")
            return Response(
                {'error': 'target_project_id is required'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            # Get target project and verify permissions
            target_project = Project.objects.get(
                id=target_project_id,
                organization=request.user.active_organization
            )
            logger.info(f"TaskAssignmentAPI: Target project found: {target_project.title}")

            # Get tasks to assign
            tasks_to_assign = Task.objects.filter(
                id__in=task_ids,
                project__organization=request.user.active_organization
            ).select_related('project')

            found_task_count = tasks_to_assign.count()
            logger.info(f"TaskAssignmentAPI: Found {found_task_count} tasks to assign")

            if not tasks_to_assign.exists():
                logger.warning("TaskAssignmentAPI: No valid tasks found for assignment")
                return Response(
                    {'error': 'No valid tasks found for assignment'},
                    status=status.HTTP_404_NOT_FOUND
                )

            assigned_count = 0
            assigned_task_ids = []

            with transaction.atomic():
                for task in tasks_to_assign:
                    logger.info(f"TaskAssignmentAPI: Processing task {task.id} from project {task.project.title}")
                    
                    # Check if user has permission to modify the source project
                    if not request.user.has_perm('tasks.change_task'):
                        logger.warning(f"TaskAssignmentAPI: User lacks permission for task {task.id}")
                        continue

                    if copy_mode:
                        # Create a copy of the task in the target project
                        new_task = Task.objects.create(
                            data=task.data,
                            project=target_project,
                            meta=task.meta,
                            overlap=task.overlap,
                            is_labeled=False,  # Reset labeling status for copied tasks
                        )
                        assigned_task_ids.append(new_task.id)
                        logger.info(f"TaskAssignmentAPI: Copied task {task.id} -> {new_task.id}")
                    else:
                        # Move the task to the target project
                        task.project = target_project
                        task.save(update_fields=['project'])
                        assigned_task_ids.append(task.id)
                        logger.info(f"TaskAssignmentAPI: Moved task {task.id} to {target_project.title}")

                    assigned_count += 1

                # Emit webhooks for task assignment
                if assigned_task_ids:
                    emit_webhooks_for_instance(
                        request.user.active_organization,
                        target_project,
                        WebhookAction.TASKS_CREATED if copy_mode else WebhookAction.TASKS_UPDATED,
                        assigned_task_ids
                    )
                    logger.info(f"TaskAssignmentAPI: Webhooks emitted for {len(assigned_task_ids)} tasks")

            logger.info(f"TaskAssignmentAPI: Successfully {'copied' if copy_mode else 'moved'} {assigned_count} tasks")
            return Response({
                'success': True,
                'message': f'Successfully {"copied" if copy_mode else "moved"} {assigned_count} tasks to project "{target_project.title}"',
                'assigned_count': assigned_count,
                'assigned_tasks': assigned_task_ids,
            })

        except Project.DoesNotExist:
            logger.error(f"TaskAssignmentAPI: Target project {target_project_id} not found")
            return Response(
                {'error': 'Target project not found or access denied'},
                status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:
            logger.error(f'TaskAssignmentAPI: Error in task assignment: {str(e)}', exc_info=True)
            return Response(
                {'error': 'Internal server error during task assignment'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


@method_decorator(
    name='post',
    decorator=swagger_auto_schema(
        tags=['Projects'],
        x_fern_sdk_group_name='projects',
        x_fern_sdk_method_name='assign',
        x_fern_audiences=['public'],
        operation_summary='Assign projects to workspace',
        operation_description="""
    Assign selected projects to a target workspace. This operation allows bulk assignment
    of projects to different workspaces for better organization.
    """,
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=['project_ids', 'target_workspace_id'],
            properties={
                'project_ids': openapi.Schema(
                    type=openapi.TYPE_ARRAY,
                    items=openapi.Schema(type=openapi.TYPE_INTEGER),
                    description='List of project IDs to assign'
                ),
                'target_workspace_id': openapi.Schema(
                    type=openapi.TYPE_INTEGER,
                    description='Target workspace ID to assign projects to'
                ),
                'copy_mode': openapi.Schema(
                    type=openapi.TYPE_BOOLEAN,
                    default=False,
                    description='If true, copy projects instead of moving them'
                ),
            }
        ),
        responses={
            '200': openapi.Response(
                description='Projects assigned successfully',
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        'success': openapi.Schema(type=openapi.TYPE_BOOLEAN),
                        'message': openapi.Schema(type=openapi.TYPE_STRING),
                        'assigned_count': openapi.Schema(type=openapi.TYPE_INTEGER),
                        'assigned_projects': openapi.Schema(
                            type=openapi.TYPE_ARRAY,
                            items=openapi.Schema(type=openapi.TYPE_INTEGER)
                        ),
                    }
                )
            ),
            '400': openapi.Response(description='Invalid request data'),
            '403': openapi.Response(description='Permission denied'),
            '404': openapi.Response(description='Workspace or projects not found'),
        },
    ),
)
class ProjectAssignmentAPI(generics.GenericAPIView):
    """
    API endpoint for assigning projects to workspaces.
    """
    permission_required = ViewClassPermission(
        POST=all_permissions.projects_change,
    )

    def check_role_permission(self, request):
        """检查用户角色权限，只有owner和admin可以访问"""
        try:
            member = OrganizationMember.objects.get(
                user=request.user,
                organization=request.user.active_organization,
                deleted_at__isnull=True
            )
            if member.role not in [OrganizationMember.ROLE_OWNER, OrganizationMember.ROLE_ADMIN]:
                raise PermissionDenied('只有组织的管理员或所有者才能访问项目分配功能')
        except OrganizationMember.DoesNotExist:
            raise PermissionDenied('您不是当前组织的成员')

    def post(self, request, *args, **kwargs):
        """
        Assign selected projects to a target workspace.
        """
        # 检查角色权限
        self.check_role_permission(request)
        
        project_ids = request.data.get('project_ids', [])
        target_workspace_id = request.data.get('target_workspace_id')
        copy_mode = request.data.get('copy_mode', False)

        logger.info(f"ProjectAssignmentAPI: User {request.user} starting project assignment")
        logger.info(f"ProjectAssignmentAPI: project_ids={project_ids}, target_workspace_id={target_workspace_id}, copy_mode={copy_mode}")

        # Validate input
        if not project_ids:
            logger.warning("ProjectAssignmentAPI: No project_ids provided")
            return Response(
                {'error': 'project_ids is required and must not be empty'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if not target_workspace_id:
            logger.warning("ProjectAssignmentAPI: No target_workspace_id provided")
            return Response(
                {'error': 'target_workspace_id is required'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            # Import here to avoid changing global imports
            from projects.models import WorkSpace, Assignment

            # Get target workspace and verify permissions
            target_workspace = WorkSpace.objects.get(
                id=target_workspace_id,
                organization=request.user.active_organization,
            )
            logger.info(f"ProjectAssignmentAPI: Target workspace found: {target_workspace.name}")

            # Get projects to assign
            projects_to_assign = Project.objects.filter(
                id__in=project_ids,
                organization=request.user.active_organization
            )

            found_project_count = projects_to_assign.count()
            logger.info(f"ProjectAssignmentAPI: Found {found_project_count} projects to assign")

            if not projects_to_assign.exists():
                logger.warning("ProjectAssignmentAPI: No valid projects found for assignment")
                return Response(
                    {'error': 'No valid projects found for assignment'},
                    status=status.HTTP_404_NOT_FOUND
                )

            assigned_count = 0
            assigned_project_ids = []

            with transaction.atomic():
                for project in projects_to_assign:
                    logger.info(f"ProjectAssignmentAPI: Processing project {project.id} - {project.title}")

                    # Create assignment if not exists (allow multiple assignments per project)
                    _, created = Assignment.objects.get_or_create(
                        project=project,
                        workspace=target_workspace,
                        defaults={
                            'assigned_by': request.user,
                            'status': Assignment.Status.PENDING,
                        },
                    )
                    if created:
                        assigned_project_ids.append(project.id)
                        assigned_count += 1

                # Emit webhooks for project assignment
                if assigned_project_ids:
                    emit_webhooks_for_instance(
                        request.user.active_organization,
                        None,
                        WebhookAction.PROJECT_UPDATED,
                        assigned_project_ids,
                    )
                    logger.info(f"ProjectAssignmentAPI: Webhooks emitted for {len(assigned_project_ids)} projects")

            logger.info(f"ProjectAssignmentAPI: Successfully assigned {assigned_count} projects")
            return Response({
                'success': True,
                'message': f'Successfully assigned {assigned_count} projects to workspace "{target_workspace.name}"',
                'assigned_count': assigned_count,
                'assigned_projects': assigned_project_ids,
            })

        except WorkSpace.DoesNotExist:
            logger.error(f"ProjectAssignmentAPI: Target workspace {target_workspace_id} not found")
            return Response(
                {'error': 'Target workspace not found or access denied'},
                status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:
            logger.error(f'ProjectAssignmentAPI: Error in project assignment: {str(e)}', exc_info=True)
            return Response(
                {'error': 'Internal server error during project assignment'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


# TODO: fix after switch to api/tasks from api/dm/tasks
@method_decorator(
    name='post',
    decorator=swagger_auto_schema(
        tags=['Tasks'],
        x_fern_sdk_group_name='tasks',
        x_fern_sdk_method_name='create',
        x_fern_audiences=['public'],
        operation_summary='Create task',
        operation_description='Create a new labeling task in Label Studio.',
        request_body=task_request_schema,
        responses={
            '201': openapi.Response(
                description='Created task', schema=TaskSerializer, examples={'application/json': task_response_example}
            )
        },
    ),
)
@method_decorator(
    name='get',
    decorator=swagger_auto_schema(
        tags=['Tasks'],
        x_fern_sdk_group_name='tasks',
        x_fern_sdk_method_name='list',
        x_fern_pagination={
            'offset': '$request.page',
            'results': '$response.tasks',
        },
        x_fern_audiences=['public'],
        operation_summary='Get tasks list',
        operation_description="""
    Retrieve a list of tasks with pagination for a specific view or project, by using filters and ordering.
    """,
        manual_parameters=[
            openapi.Parameter(name='view', type=openapi.TYPE_INTEGER, in_=openapi.IN_QUERY, description='View ID'),
            openapi.Parameter(
                name='project', type=openapi.TYPE_INTEGER, in_=openapi.IN_QUERY, description='Project ID'
            ),
            openapi.Parameter(
                name='resolve_uri',
                type=openapi.TYPE_BOOLEAN,
                in_=openapi.IN_QUERY,
                description='Resolve task data URIs using Cloud Storage',
            ),
            openapi.Parameter(
                name='fields',
                type=openapi.TYPE_STRING,
                enum=['all', 'task_only'],
                default='task_only',
                in_=openapi.IN_QUERY,
                description='Set to "all" if you want to include annotations and predictions in the response',
            ),
            openapi.Parameter(
                name='review',
                type=openapi.TYPE_BOOLEAN,
                in_=openapi.IN_QUERY,
                description='Get tasks for review',
            ),
            openapi.Parameter(
                name='include',
                type=openapi.TYPE_STRING,
                in_=openapi.IN_QUERY,
                description='Specify which fields to include in the response',
            ),
            openapi.Parameter(
                name='query',
                type=openapi.TYPE_STRING,
                in_=openapi.IN_QUERY,
                description='Additional query to filter tasks. It must be JSON encoded string of dict containing '
                'one of the following parameters: `{"filters": ..., "selectedItems": ..., "ordering": ...}`. Check '
                '[Data Manager > Create View > see `data` field](#tag/Data-Manager/operation/api_dm_views_create) '
                'for more details about filters, selectedItems and ordering.\n\n'
                '* **filters**: dict with `"conjunction"` string (`"or"` or `"and"`) and list of filters in `"items"` array. '
                'Each filter is a dictionary with keys: `"filter"`, `"operator"`, `"type"`, `"value"`. '
                '[Read more about available filters](https://labelstud.io/sdk/data_manager.html)<br/>'
                '                   Example: `{"conjunction": "or", "items": [{"filter": "filter:tasks:completed_at", "operator": "greater", "type": "Datetime", "value": "2021-01-01T00:00:00.000Z"}]}`\n'
                '* **selectedItems**: dictionary with keys: `"all"`, `"included"`, `"excluded"`. If "all" is `false`, `"included"` must be used. If "all" is `true`, `"excluded"` must be used.<br/>'
                '                   Examples: `{"all": false, "included": [1, 2, 3]}` or `{"all": true, "excluded": [4, 5]}`\n'
                '* **ordering**: list of fields to order by. Currently, ordering is supported by only one parameter. <br/>\n'
                '                   Example: `["completed_at"]`',
            ),
        ],
        responses={
            '200': openapi.Response(
                description='Tasks list',
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        'tasks': openapi.Schema(
                            description='List of tasks',
                            type=openapi.TYPE_ARRAY,
                            items=openapi.Schema(
                                description='Task object',
                                type=openapi.TYPE_OBJECT,
                                # TODO: provide schema for DataManagerTaskSerializer
                                # Right now the schema is defined in override.yml to ensure each item in paginated response is Task object derived from "#/components/schemas/Task"
                                # We need to figure out more elegant way to define schema for DataManagerTaskSerializer to keep it in sync with Task object
                            ),
                        ),
                        'total': openapi.Schema(description='Total number of tasks', type=openapi.TYPE_INTEGER),
                        'total_annotations': openapi.Schema(
                            description='Total number of annotations', type=openapi.TYPE_INTEGER
                        ),
                        'total_predictions': openapi.Schema(
                            description='Total number of predictions', type=openapi.TYPE_INTEGER
                        ),
                    },
                ),
            )
        },
    ),
)
class TaskListAPI(DMTaskListAPI):
    serializer_class = TaskSerializer
    permission_required = ViewClassPermission(
        GET=all_permissions.tasks_view,
        POST=all_permissions.tasks_create,
    )
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['project']

    def filter_queryset(self, queryset):
        queryset = super().filter_queryset(queryset)
        return queryset.filter(project__organization=self.request.user.active_organization)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        project_id = self.request.data.get('project')
        if project_id:
            context['project'] = generics.get_object_or_404(Project, pk=project_id)
        return context

    def perform_create(self, serializer):
        project_id = self.request.data.get('project')
        project = generics.get_object_or_404(Project, pk=project_id)
        instance = serializer.save(project=project)
        emit_webhooks_for_instance(
            self.request.user.active_organization, project, WebhookAction.TASKS_CREATED, [instance]
        )


@method_decorator(
    name='get',
    decorator=swagger_auto_schema(
        tags=['Tasks'],
        x_fern_sdk_group_name='tasks',
        x_fern_sdk_method_name='get',
        x_fern_audiences=['public'],
        operation_summary='Get task',
        operation_description="""
        Get task data, metadata, annotations and other attributes for a specific labeling task by task ID.
        """,
        manual_parameters=[
            openapi.Parameter(name='id', type=openapi.TYPE_STRING, in_=openapi.IN_PATH, description='Task ID'),
        ],
        request_body=no_body,
        responses={
            '200': openapi.Response(
                description='Task',
                schema=DataManagerTaskSerializer,
                examples={'application/json': dm_task_response_example},
            )
        },
    ),
)
@method_decorator(
    name='patch',
    decorator=swagger_auto_schema(
        tags=['Tasks'],
        x_fern_sdk_group_name='tasks',
        x_fern_sdk_method_name='update',
        x_fern_audiences=['public'],
        operation_summary='Update task',
        operation_description='Update the attributes of an existing labeling task.',
        manual_parameters=[
            openapi.Parameter(name='id', type=openapi.TYPE_STRING, in_=openapi.IN_PATH, description='Task ID'),
        ],
        request_body=task_request_schema,
        responses={
            '200': openapi.Response(
                description='Updated task', schema=TaskSerializer, examples={'application/json': task_response_example}
            )
        },
    ),
)
@method_decorator(
    name='delete',
    decorator=swagger_auto_schema(
        tags=['Tasks'],
        x_fern_sdk_group_name='tasks',
        x_fern_sdk_method_name='delete',
        x_fern_audiences=['public'],
        operation_summary='Delete task',
        operation_description='Delete a task in Label Studio. This action cannot be undone!',
        manual_parameters=[
            openapi.Parameter(name='id', type=openapi.TYPE_STRING, in_=openapi.IN_PATH, description='Task ID'),
        ],
        request_body=no_body,
    ),
)
class TaskAPI(generics.RetrieveUpdateDestroyAPIView):
    parser_classes = (JSONParser, FormParser, MultiPartParser)
    permission_required = ViewClassPermission(
        GET=all_permissions.tasks_view,
        PUT=all_permissions.tasks_change,
        PATCH=all_permissions.tasks_change,
        DELETE=all_permissions.tasks_delete,
    )

    def initial(self, request, *args, **kwargs):
        self.task = self.get_object()
        return super().initial(request, *args, **kwargs)

    @staticmethod
    def prefetch(queryset):
        return queryset.prefetch_related(
            'annotations',
            'predictions',
            'annotations__completed_by',
            'project',
            'io_storages_azureblobimportstoragelink',
            'io_storages_gcsimportstoragelink',
            'io_storages_localfilesimportstoragelink',
            'io_storages_redisimportstoragelink',
            'io_storages_s3importstoragelink',
            'file_upload',
            'project__ml_backends',
        )

    def get_retrieve_serializer_context(self, request):
        fields = ['drafts', 'predictions', 'annotations']

        return {
            'resolve_uri': True,
            'predictions': 'predictions' in fields,
            'annotations': 'annotations' in fields,
            'drafts': 'drafts' in fields,
            'request': request,
        }

    def get(self, request, pk):
        context = self.get_retrieve_serializer_context(request)
        context['project'] = project = self.task.project

        # get prediction
        if (
            project.evaluate_predictions_automatically or project.show_collab_predictions
        ) and not self.task.predictions.exists():
            evaluate_predictions([self.task])
            self.task.refresh_from_db()

        serializer = self.get_serializer_class()(
            self.task, many=False, context=context, expand=['annotations.completed_by']
        )
        data = serializer.data
        return Response(data)

    def get_queryset(self):
        task_id = self.request.parser_context['kwargs'].get('pk')
        task = generics.get_object_or_404(Task, pk=task_id)
        review = bool_from_request(self.request.GET, 'review', False)
        selected = {'all': False, 'included': [self.kwargs.get('pk')]}
        if review:
            kwargs = {'fields_for_evaluation': ['annotators', 'reviewed']}
        else:
            kwargs = {'all_fields': True}
        project = self.request.query_params.get('project') or self.request.data.get('project')
        if not project:
            project = task.project.id
        return self.prefetch(
            Task.prepared.get_queryset(
                prepare_params=PrepareParams(project=project, selectedItems=selected, request=self.request), **kwargs
            )
        )

    def get_serializer_class(self):
        # GET => task + annotations + predictions + drafts
        if self.request.method == 'GET':
            return DataManagerTaskSerializer

        # POST, PATCH, PUT
        else:
            return TaskSimpleSerializer

    def patch(self, request, *args, **kwargs):
        return super(TaskAPI, self).patch(request, *args, **kwargs)

    @api_webhook_for_delete(WebhookAction.TASKS_DELETED)
    def delete(self, request, *args, **kwargs):
        return super(TaskAPI, self).delete(request, *args, **kwargs)

    @swagger_auto_schema(auto_schema=None)
    def put(self, request, *args, **kwargs):
        return super(TaskAPI, self).put(request, *args, **kwargs)


@method_decorator(
    name='get',
    decorator=swagger_auto_schema(
        tags=['Annotations'],
        operation_summary='Get annotation by its ID',
        operation_description='Retrieve a specific annotation for a task using the annotation result ID.',
        x_fern_sdk_group_name='annotations',
        x_fern_sdk_method_name='get',
        x_fern_audiences=['public'],
        request_body=no_body,
        responses={
            '200': openapi.Response(
                description='Retrieved annotation',
                schema=AnnotationSerializer,
                examples={'application/json': annotation_response_example},
            )
        },
    ),
)
@method_decorator(
    name='patch',
    decorator=swagger_auto_schema(
        tags=['Annotations'],
        x_fern_sdk_group_name='annotations',
        x_fern_sdk_method_name='update',
        x_fern_audiences=['public'],
        operation_summary='Update annotation',
        operation_description='Update existing attributes on an annotation.',
        request_body=annotation_request_schema,
        responses={
            '200': openapi.Response(
                description='Updated annotation',
                schema=AnnotationSerializer,
                examples={'application/json': annotation_response_example},
            )
        },
    ),
)
@method_decorator(
    name='delete',
    decorator=swagger_auto_schema(
        tags=['Annotations'],
        x_fern_sdk_group_name='annotations',
        x_fern_sdk_method_name='delete',
        x_fern_audiences=['public'],
        operation_summary='Delete annotation',
        operation_description="Delete an annotation. This action can't be undone!",
        request_body=no_body,
    ),
)
class AnnotationAPI(generics.RetrieveUpdateDestroyAPIView):
    parser_classes = (JSONParser, FormParser, MultiPartParser)
    permission_required = ViewClassPermission(
        GET=all_permissions.annotations_view,
        PUT=all_permissions.annotations_change,
        PATCH=all_permissions.annotations_change,
        DELETE=all_permissions.annotations_delete,
    )

    serializer_class = AnnotationSerializer
    queryset = Annotation.objects.all()

    def perform_destroy(self, annotation):
        annotation.delete()

    def update(self, request, *args, **kwargs):
        # save user history with annotator_id, time & annotation result
        annotation = self.get_object()
        # use updated instead of save to avoid duplicated signals
        Annotation.objects.filter(id=annotation.id).update(updated_by=request.user)

        task = annotation.task
        if self.request.data.get('ground_truth'):
            task.ensure_unique_groundtruth(annotation_id=annotation.id)
        task.update_is_labeled()
        task.save()  # refresh task metrics

        result = super(AnnotationAPI, self).update(request, *args, **kwargs)

        task.update_is_labeled()
        task.save(update_fields=['updated_at'])  # refresh task metrics
        return result

    def get(self, request, *args, **kwargs):
        return super(AnnotationAPI, self).get(request, *args, **kwargs)

    @api_webhook(WebhookAction.ANNOTATION_UPDATED)
    @swagger_auto_schema(auto_schema=None)
    def put(self, request, *args, **kwargs):
        return super(AnnotationAPI, self).put(request, *args, **kwargs)

    @api_webhook(WebhookAction.ANNOTATION_UPDATED)
    def patch(self, request, *args, **kwargs):
        return super(AnnotationAPI, self).patch(request, *args, **kwargs)

    @api_webhook_for_delete(WebhookAction.ANNOTATIONS_DELETED)
    def delete(self, request, *args, **kwargs):
        return super(AnnotationAPI, self).delete(request, *args, **kwargs)


@method_decorator(
    name='get',
    decorator=swagger_auto_schema(
        tags=['Annotations'],
        x_fern_sdk_group_name='annotations',
        x_fern_sdk_method_name='list',
        x_fern_audiences=['public'],
        operation_summary='Get all task annotations',
        operation_description='List all annotations for a task.',
        manual_parameters=[
            openapi.Parameter(name='id', type=openapi.TYPE_INTEGER, in_=openapi.IN_PATH, description='Task ID'),
        ],
        request_body=no_body,
        responses={
            '200': openapi.Response(
                description='Annotation',
                schema=AnnotationSerializer(many=True),
                examples={'application/json': [annotation_response_example]},
            )
        },
    ),
)
@method_decorator(
    name='post',
    decorator=swagger_auto_schema(
        tags=['Annotations'],
        x_fern_sdk_group_name='annotations',
        x_fern_sdk_method_name='create',
        x_fern_audiences=['public'],
        operation_summary='Create annotation',
        operation_description="""
        Add annotations to a task like an annotator does. The content of the result field depends on your 
        labeling configuration. For example, send the following data as part of your POST 
        request to send an empty annotation with the ID of the user who completed the task:
        
        ```json
        {
        "result": {},
        "was_cancelled": true,
        "ground_truth": true,
        "lead_time": 0,
        "task": 0
        "completed_by": 123
        } 
        ```
        """,
        manual_parameters=[
            openapi.Parameter(name='id', type=openapi.TYPE_INTEGER, in_=openapi.IN_PATH, description='Task ID'),
        ],
        request_body=annotation_request_schema,
        responses={
            '201': openapi.Response(
                description='Created annotation',
                schema=AnnotationSerializer,
                examples={'application/json': annotation_response_example},
            )
        },
    ),
)
class AnnotationsListAPI(GetParentObjectMixin, generics.ListCreateAPIView):
    parser_classes = (JSONParser, FormParser, MultiPartParser)
    permission_required = ViewClassPermission(
        GET=all_permissions.annotations_view,
        POST=all_permissions.annotations_create,
    )
    parent_queryset = Task.objects.all()

    serializer_class = AnnotationSerializer

    def get(self, request, *args, **kwargs):
        return super(AnnotationsListAPI, self).get(request, *args, **kwargs)

    @api_webhook(WebhookAction.ANNOTATION_CREATED)
    def post(self, request, *args, **kwargs):
        return super(AnnotationsListAPI, self).post(request, *args, **kwargs)

    def get_queryset(self):
        task = generics.get_object_or_404(Task.objects.for_user(self.request.user), pk=self.kwargs.get('pk', 0))
        return Annotation.objects.filter(Q(task=task) & Q(was_cancelled=False)).order_by('pk')

    def delete_draft(self, draft_id, annotation_id):
        try:
            draft = AnnotationDraft.objects.get(id=draft_id)
            # We call delete on the individual draft object because
            # AnnotationDraft#delete has special behavior (updating created_labels_drafts).
            # This special behavior won't be triggered if we call delete on the queryset.
            # Only for drafts with empty annotation_id, other ones deleted by signal
            draft.delete()
        except AnnotationDraft.DoesNotExist:
            pass

    def perform_create(self, ser):
        task = self.get_parent_object()
        # annotator has write access only to annotations and it can't be checked it after serializer.save()
        user = self.request.user

        # updates history
        result = ser.validated_data.get('result')
        extra_args = {'task_id': self.kwargs['pk'], 'project_id': task.project_id}

        # save stats about how well annotator annotations coincide with current prediction
        # only for finished task annotations
        if result is not None:
            prediction = Prediction.objects.filter(task=task, model_version=task.project.model_version)
            if prediction.exists():
                prediction = prediction.first()
                prediction_ser = PredictionSerializer(prediction).data
            else:
                logger.debug(f'User={self.request.user}: there are no predictions for task={task}')
                prediction_ser = {}
            # serialize annotation
            extra_args.update({'prediction': prediction_ser, 'updated_by': user})

        if 'was_cancelled' in self.request.GET:
            extra_args['was_cancelled'] = bool_from_request(self.request.GET, 'was_cancelled', False)

        if 'completed_by' not in ser.validated_data:
            extra_args['completed_by'] = self.request.user

        draft_id = self.request.data.get('draft_id')
        draft = AnnotationDraft.objects.filter(id=draft_id).first()
        if draft:
            # draft permission check
            if draft.task_id != task.id or not draft.has_permission(user) or draft.user_id != user.id:
                raise PermissionDenied(f'You have no permission to draft id:{draft_id}')

        if draft is not None and flag_set(
            'fflag_feat_back_lsdv_5035_use_created_at_from_draft_for_annotation_256052023_short', user='auto'
        ):
            # if the annotation will be created from draft - get created_at from draft to keep continuity of history
            extra_args['draft_created_at'] = draft.created_at

        # create annotation
        logger.debug(f'User={self.request.user}: save annotation')
        annotation = ser.save(**extra_args)

        logger.debug(f'Save activity for user={self.request.user}')
        self.request.user.activity_at = timezone.now()
        self.request.user.save()

        # Release task if it has been taken at work (it should be taken by the same user, or it makes sentry error
        logger.debug(f'User={user} releases task={task}')
        task.release_lock(user)

        # if annotation created from draft - remove this draft
        if draft_id is not None:
            logger.debug(f'Remove draft {draft_id} after creating annotation {annotation.id}')
            self.delete_draft(draft_id, annotation.id)

        if self.request.data.get('ground_truth'):
            annotation.task.ensure_unique_groundtruth(annotation_id=annotation.id)

        fill_history_annotation(user, task, annotation)

        return annotation


class AnnotationDraftListAPI(generics.ListCreateAPIView):
    parser_classes = (JSONParser, MultiPartParser, FormParser)
    serializer_class = AnnotationDraftSerializer
    permission_required = ViewClassPermission(
        GET=all_permissions.annotations_view,
        POST=all_permissions.annotations_create,
    )
    queryset = AnnotationDraft.objects.all()
    swagger_schema = None

    def filter_queryset(self, queryset):
        task_id = self.kwargs['pk']
        return queryset.filter(task_id=task_id)

    def perform_create(self, serializer):
        task_id = self.kwargs['pk']
        annotation_id = self.kwargs.get('annotation_id')
        user = self.request.user
        logger.debug(f'User {user} is going to create draft for task={task_id}, annotation={annotation_id}')
        serializer.save(task_id=self.kwargs['pk'], annotation_id=annotation_id, user=self.request.user)


class AnnotationDraftAPI(generics.RetrieveUpdateDestroyAPIView):
    parser_classes = (JSONParser, MultiPartParser, FormParser)
    serializer_class = AnnotationDraftSerializer
    queryset = AnnotationDraft.objects.all()
    permission_required = ViewClassPermission(
        GET=all_permissions.annotations_view,
        PUT=all_permissions.annotations_change,
        PATCH=all_permissions.annotations_change,
        DELETE=all_permissions.annotations_delete,
    )
    swagger_schema = None


@method_decorator(
    name='list',
    decorator=swagger_auto_schema(
        tags=['Predictions'],
        x_fern_sdk_group_name='predictions',
        x_fern_sdk_method_name='list',
        x_fern_audiences=['public'],
        operation_summary='List predictions',
        filter_inspectors=[DjangoFilterDescriptionInspector],
        operation_description='List all predictions and their IDs.',
        manual_parameters=[
            openapi.Parameter(
                name='task',
                type=openapi.TYPE_INTEGER,
                in_=openapi.IN_QUERY,
                description='Filter predictions by task ID',
            ),
            openapi.Parameter(
                name='project',
                type=openapi.TYPE_INTEGER,
                in_=openapi.IN_QUERY,
                description='Filter predictions by project ID',
            ),
        ],
        request_body=no_body,
        responses={
            '200': openapi.Response(
                description='Predictions list',
                schema=PredictionSerializer(many=True),
                examples={'application/json': [prediction_response_example]},
            )
        },
    ),
)
@method_decorator(
    name='create',
    decorator=swagger_auto_schema(
        tags=['Predictions'],
        x_fern_sdk_group_name='predictions',
        x_fern_sdk_method_name='create',
        x_fern_audiences=['public'],
        operation_summary='Create prediction',
        operation_description='Create a prediction for a specific task.',
        request_body=prediction_request_schema,
        responses={
            '201': openapi.Response(
                description='Created prediction',
                schema=PredictionSerializer,
                examples={'application/json': prediction_response_example},
            )
        },
    ),
)
@method_decorator(
    name='retrieve',
    decorator=swagger_auto_schema(
        tags=['Predictions'],
        x_fern_sdk_group_name='predictions',
        x_fern_sdk_method_name='get',
        x_fern_audiences=['public'],
        operation_summary='Get prediction details',
        operation_description='Get details about a specific prediction by its ID.',
        manual_parameters=[
            openapi.Parameter(name='id', type=openapi.TYPE_INTEGER, in_=openapi.IN_PATH, description='Prediction ID'),
        ],
        request_body=no_body,
        responses={
            '200': openapi.Response(
                description='Prediction details',
                schema=PredictionSerializer,
                examples={'application/json': prediction_response_example},
            )
        },
    ),
)
@method_decorator(
    name='update',
    decorator=swagger_auto_schema(
        tags=['Predictions'],
        operation_summary='Put prediction',
        x_fern_audiences=['internal'],
        operation_description='Overwrite prediction data by prediction ID.',
        manual_parameters=[
            openapi.Parameter(name='id', type=openapi.TYPE_INTEGER, in_=openapi.IN_PATH, description='Prediction ID'),
        ],
        request_body=prediction_request_schema,
        responses={
            '200': openapi.Response(
                description='Updated prediction',
                schema=PredictionSerializer,
                examples={'application/json': prediction_response_example},
            )
        },
    ),
)
@method_decorator(
    name='partial_update',
    decorator=swagger_auto_schema(
        tags=['Predictions'],
        x_fern_sdk_group_name='predictions',
        x_fern_sdk_method_name='update',
        x_fern_audiences=['public'],
        operation_summary='Update prediction',
        operation_description='Update prediction data by prediction ID.',
        manual_parameters=[
            openapi.Parameter(name='id', type=openapi.TYPE_INTEGER, in_=openapi.IN_PATH, description='Prediction ID'),
        ],
        request_body=prediction_request_schema,
        responses={
            '200': openapi.Response(
                description='Updated prediction',
                schema=PredictionSerializer,
                examples={'application/json': prediction_response_example},
            )
        },
    ),
)
@method_decorator(
    name='destroy',
    decorator=swagger_auto_schema(
        tags=['Predictions'],
        x_fern_sdk_group_name='predictions',
        x_fern_sdk_method_name='delete',
        x_fern_audiences=['public'],
        operation_summary='Delete prediction',
        operation_description='Delete a prediction by prediction ID.',
        manual_parameters=[
            openapi.Parameter(name='id', type=openapi.TYPE_INTEGER, in_=openapi.IN_PATH, description='Prediction ID'),
        ],
        request_body=no_body,
    ),
)
class PredictionAPI(viewsets.ModelViewSet):
    serializer_class = PredictionSerializer
    permission_required = all_permissions.predictions_any
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['task', 'task__project', 'project']

    def get_queryset(self):
        if flag_set(
            'fflag_perf_back_lsdv_4695_update_prediction_query_to_use_direct_project_relation',
            user='auto',
        ):
            return Prediction.objects.filter(project__organization=self.request.user.active_organization)
        else:
            return Prediction.objects.filter(task__project__organization=self.request.user.active_organization)


@method_decorator(name='get', decorator=swagger_auto_schema(auto_schema=None))
@method_decorator(
    name='post',
    decorator=swagger_auto_schema(
        tags=['Annotations'],
        x_fern_audiences=['internal'],
        operation_summary='Convert annotation to draft',
        operation_description='Convert annotation to draft',
    ),
)
class AnnotationConvertAPI(generics.RetrieveAPIView):
    permission_required = ViewClassPermission(POST=all_permissions.annotations_change)
    queryset = Annotation.objects.all()

    def process_intermediate_state(self, annotation, draft):
        pass

    def post(self, request, *args, **kwargs):
        annotation = self.get_object()
        organization = annotation.project.organization
        project = annotation.project

        pk = annotation.pk

        with transaction.atomic():
            draft = AnnotationDraft.objects.create(
                result=annotation.result,
                lead_time=annotation.lead_time,
                task=annotation.task,
                annotation=None,
                user=request.user,
            )

            self.process_intermediate_state(annotation, draft)

            annotation.delete()

        emit_webhooks_for_instance(organization, project, WebhookAction.ANNOTATIONS_DELETED, [pk])
        data = AnnotationDraftSerializer(instance=draft).data
        return Response(status=201, data=data)


@method_decorator(
    name='get',
    decorator=swagger_auto_schema(
        tags=['Tasks'],
        x_fern_sdk_group_name='tasks',
        x_fern_sdk_method_name='annotator_list',
        x_fern_audiences=['public'],
        operation_summary='Get annotator tasks list',
        operation_description="""
        获取标注员的任务列表。此API返回分配给当前用户的所有任务，支持状态筛选和搜索功能。
        返回的任务包含项目信息、任务状态、标题和描述等字段。
        """,
        manual_parameters=[
            openapi.Parameter(
                name='status',
                type=openapi.TYPE_STRING,
                enum=['all', 'pending', 'completed'],
                default='all',
                in_=openapi.IN_QUERY,
                description='任务状态筛选：all(全部), pending(待处理), completed(已完成)'
            ),
            openapi.Parameter(
                name='search',
                type=openapi.TYPE_STRING,
                in_=openapi.IN_QUERY,
                description='搜索关键词，用于在任务标题、描述和项目名称中搜索'
            ),
            openapi.Parameter(
                name='page',
                type=openapi.TYPE_INTEGER,
                default=1,
                in_=openapi.IN_QUERY,
                description='页码'
            ),
            openapi.Parameter(
                name='page_size',
                type=openapi.TYPE_INTEGER,
                default=20,
                in_=openapi.IN_QUERY,
                description='每页任务数量'
            ),
        ],
        responses={
            '200': openapi.Response(
                description='标注员任务列表',
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        'tasks': openapi.Schema(
                            description='任务列表',
                            type=openapi.TYPE_ARRAY,
                            items=openapi.Schema(
                                description='任务对象',
                                type=openapi.TYPE_OBJECT,
                                properties={
                                    'id': openapi.Schema(type=openapi.TYPE_INTEGER, description='任务ID'),
                                    'title': openapi.Schema(type=openapi.TYPE_STRING, description='任务标题'),
                                    'description': openapi.Schema(type=openapi.TYPE_STRING, description='任务描述'),
                                    'project_name': openapi.Schema(type=openapi.TYPE_STRING, description='项目名称'),
                                    'project_id': openapi.Schema(type=openapi.TYPE_INTEGER, description='项目ID'),
                                    'status': openapi.Schema(type=openapi.TYPE_STRING, description='任务状态'),
                                    'created_at': openapi.Schema(type=openapi.TYPE_STRING, description='创建时间'),
                                    'updated_at': openapi.Schema(type=openapi.TYPE_STRING, description='更新时间'),
                                    'is_labeled': openapi.Schema(type=openapi.TYPE_BOOLEAN, description='是否已标注'),
                                }
                            )
                        ),
                        'total': openapi.Schema(description='总任务数', type=openapi.TYPE_INTEGER),
                        'page': openapi.Schema(description='当前页码', type=openapi.TYPE_INTEGER),
                        'page_size': openapi.Schema(description='每页数量', type=openapi.TYPE_INTEGER),
                    }
                )
            ),
            '403': openapi.Response(description='权限不足'),
        },
    ),
)
class AnnotatorTaskListAPI(generics.ListAPIView):
    """标注员任务列表API，用于标注员查看分配给自己的任务"""
    
    serializer_class = AnnotatorTaskSerializer
    permission_required = ViewClassPermission(
        GET=all_permissions.tasks_view,
    )
    pagination_class = ProjectListPagination
    
    def get_queryset(self):
        """获取当前用户有权限访问的任务"""
        user = self.request.user
        
        # 获取分配给当前用户的任务
        # 通过ProjectUserAssignment表查找分配给用户的任务
        from projects.models import ProjectUserAssignment
        
        # 查找分配给当前用户的项目任务
        assigned_project_ids = ProjectUserAssignment.objects.filter(
            assigned_to=user,
            status__in=['pending', 'in_progress', 'completed']
        ).values_list('project_id', flat=True)
        
        # 获取这些项目下的所有任务
        queryset = Task.objects.filter(
            project_id__in=assigned_project_ids,
            project__organization=user.active_organization
        ).select_related('project').prefetch_related('annotations')
        
        # 应用状态筛选
        status_filter = self.request.query_params.get('status', 'all')
        if status_filter != 'all':
            if status_filter == 'pending':
                queryset = queryset.filter(is_labeled=False)
            elif status_filter == 'completed':
                queryset = queryset.filter(is_labeled=True)
        
        # 应用搜索筛选
        search_term = self.request.query_params.get('search', '')
        if search_term:
            # 在任务数据中搜索
            queryset = queryset.filter(
                Q(data__icontains=search_term) |
                Q(project__title__icontains=search_term)
            )
        
        # 按创建时间倒序排列
        return queryset.order_by('-created_at')
    
    def list(self, request, *args, **kwargs):
        """重写list方法以返回自定义格式"""
        queryset = self.filter_queryset(self.get_queryset())
        
        # 分页
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            paginated_response = self.get_paginated_response(serializer.data)
            
            # 返回自定义格式
            return Response({
                'tasks': paginated_response.data['results'],
                'total': paginated_response.data['count'],
                'page': int(request.query_params.get('page', 1)),
                'page_size': int(request.query_params.get('page_size', 20)),
            })
        
        # 如果没有分页
        serializer = self.get_serializer(queryset, many=True)
        return Response({
            'tasks': serializer.data,
            'total': queryset.count(),
            'page': 1,
            'page_size': queryset.count(),
        })
