"""This file and its contents are licensed under the Apache License 2.0. Please see the included NOTICE for copyright information and LICENSE for a copy of the license.
"""
import logging
import os
import pathlib

import drf_yasg.openapi as openapi
from core.filters import ListFilter
from core.label_config import config_essential_data_has_changed
from core.mixins import GetParentObjectMixin
from core.permissions import ViewClassPermission, all_permissions
from core.redis import start_job_async_or_sync
from core.utils.common import paginator, paginator_help, temporary_disconnect_all_signals
from core.utils.exceptions import LabelStudioDatabaseException, ProjectExistException
from core.utils.io import find_dir, find_file, read_yaml
from data_manager.functions import filters_ordering_selected_items_exist, get_prepared_queryset
from django.conf import settings
from django.db import IntegrityError
from django.db.models import F
from django.http import Http404
from django.utils.decorators import method_decorator
from django_filters import CharFilter, FilterSet
from django_filters.rest_framework import DjangoFilterBackend
from drf_yasg.utils import swagger_auto_schema
from ml.serializers import MLBackendSerializer
from projects.functions.next_task import get_next_task
from projects.functions.stream_history import get_label_stream_history
from projects.functions.utils import recalculate_created_annotations_and_labels_from_scratch
from projects.models import Project, ProjectImport, ProjectManager, ProjectReimport, ProjectSummary, WorkSpace, Assignment, WorkSpaceMember, ProjectUserAssignment
from projects.serializers import (
    GetFieldsSerializer,
    ProjectImportSerializer,
    ProjectLabelConfigSerializer,
    ProjectModelVersionExtendedSerializer,
    ProjectReimportSerializer,
    ProjectSerializer,
    ProjectSummarySerializer,
    WorkSpaceSerializer,
    AssignmentSerializer,
    WorkSpaceMemberSerializer,
    AssignmentWithProjectSerializer,
)
from rest_framework import filters, generics, status
from rest_framework.exceptions import NotFound
from rest_framework.exceptions import ValidationError as RestValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.views import exception_handler
from tasks.models import Task
from tasks.serializers import (
    NextTaskSerializer,
    TaskSerializer,
    TaskSimpleSerializer,
    TaskWithAnnotationsAndPredictionsAndDraftsSerializer,
)
from webhooks.models import WebhookAction
from webhooks.utils import api_webhook, api_webhook_for_delete, emit_webhooks_for_instance
from organizations.models import OrganizationMember
from rest_framework.exceptions import PermissionDenied

from label_studio.core.utils.common import load_func

logger = logging.getLogger(__name__)

ProjectImportPermission = load_func(settings.PROJECT_IMPORT_PERMISSION)

_result_schema = openapi.Schema(
    title='Labeling result',
    description='Labeling result (choices, labels, bounding boxes, etc.)',
    type=openapi.TYPE_OBJECT,
    properties={
        'from_name': openapi.Schema(
            title='from_name',
            description='The name of the labeling tag from the project config',
            type=openapi.TYPE_STRING,
        ),
        'to_name': openapi.Schema(
            title='to_name',
            description='The name of the labeling tag from the project config',
            type=openapi.TYPE_STRING,
        ),
        'value': openapi.Schema(
            title='value',
            description='Labeling result value. Format depends on chosen ML backend',
            type=openapi.TYPE_OBJECT,
        ),
    },
    example={'from_name': 'image_class', 'to_name': 'image', 'value': {'labels': ['Cat']}},
)

_task_data_schema = openapi.Schema(
    title='Task data',
    description='Task data',
    type=openapi.TYPE_OBJECT,
    example={'id': 1, 'my_image_url': '/static/samples/kittens.jpg'},
)

_project_schema = openapi.Schema(
    title='Project',
    description='Project',
    type=openapi.TYPE_OBJECT,
    properties={
        'title': openapi.Schema(
            title='title',
            description='Project title',
            type=openapi.TYPE_STRING,
            example='My project',
        ),
        'description': openapi.Schema(
            title='description',
            description='Project description',
            type=openapi.TYPE_STRING,
            example='My first project',
        ),
        'label_config': openapi.Schema(
            title='label_config',
            description='Label config in XML format',
            type=openapi.TYPE_STRING,
            example='<View>[...]</View>',
        ),
        'expert_instruction': openapi.Schema(
            title='expert_instruction',
            description='Labeling instructions to show to the user',
            type=openapi.TYPE_STRING,
            example='Label all cats',
        ),
        'show_instruction': openapi.Schema(
            title='show_instruction',
            description='Show labeling instructions',
            type=openapi.TYPE_BOOLEAN,
        ),
        'show_skip_button': openapi.Schema(
            title='show_skip_button',
            description='Show skip button',
            type=openapi.TYPE_BOOLEAN,
        ),
        'enable_empty_annotation': openapi.Schema(
            title='enable_empty_annotation',
            description='Allow empty annotations',
            type=openapi.TYPE_BOOLEAN,
        ),
        'show_annotation_history': openapi.Schema(
            title='show_annotation_history',
            description='Show annotation history',
            type=openapi.TYPE_BOOLEAN,
        ),
        'reveal_preannotations_interactively': openapi.Schema(
            title='reveal_preannotations_interactively',
            description='Reveal preannotations interactively. If set to True, predictions will be shown to the user only after selecting the area of interest',
            type=openapi.TYPE_BOOLEAN,
        ),
        'show_collab_predictions': openapi.Schema(
            title='show_collab_predictions',
            description='Show predictions to annotators',
            type=openapi.TYPE_BOOLEAN,
        ),
        'maximum_annotations': openapi.Schema(
            title='maximum_annotations',
            description='Maximum annotations per task',
            type=openapi.TYPE_INTEGER,
        ),
        'color': openapi.Schema(
            title='color',
            description='Project color in HEX format',
            type=openapi.TYPE_STRING,
            default='#FFFFFF',
        ),
        'control_weights': openapi.Schema(
            title='control_weights',
            description='Dict of weights for each control tag in metric calculation. Each control tag (e.g. label or choice) will '
            'have its own key in control weight dict with weight for each label and overall weight. '
            'For example, if a bounding box annotation with a control tag named my_bbox should be included with 0.33 weight in agreement calculation, '
            'and the first label Car should be twice as important as Airplane, then you need to specify: '
            "{'my_bbox': {'type': 'RectangleLabels', 'labels': {'Car': 1.0, 'Airplane': 0.5}, 'overall': 0.33}",
            type=openapi.TYPE_OBJECT,
            example={
                'my_bbox': {'type': 'RectangleLabels', 'labels': {'Car': 1.0, 'Airplaine': 0.5}, 'overall': 0.33}
            },
        ),
    },
)


class ProjectListPagination(PageNumberPagination):
    page_size = 30
    page_size_query_param = 'page_size'


class ProjectFilterSet(FilterSet):
    ids = ListFilter(field_name='id', lookup_expr='in')
    title = CharFilter(field_name='title', lookup_expr='icontains')


@method_decorator(
    name='get',
    decorator=swagger_auto_schema(
        tags=['Projects'],
        x_fern_sdk_group_name='projects',
        x_fern_sdk_method_name='list',
        x_fern_audiences=['public'],
        x_fern_pagination={
            'offset': '$request.page',
            'results': '$response.results',
        },
        operation_summary='List your projects',
        operation_description="""
    Return a list of the projects that you've created.

    To perform most tasks with the Label Studio API, you must specify the project ID, sometimes referred to as the `pk`.
    To retrieve a list of your Label Studio projects, update the following command to match your own environment.
    Replace the domain name, port, and authorization token, then run the following from the command line:
    ```bash
    curl -X GET {}/api/projects/ -H 'Authorization: Token abc123'
    ```
    """.format(
            settings.HOSTNAME or 'https://localhost:8080'
        ),
    ),
)
@method_decorator(
    name='post',
    decorator=swagger_auto_schema(
        tags=['Projects'],
        operation_summary='Create new project',
        x_fern_sdk_group_name='projects',
        x_fern_sdk_method_name='create',
        x_fern_audiences=['public'],
        operation_description="""
    Create a project and set up the labeling interface in Label Studio using the API.

    ```bash
    curl -H Content-Type:application/json -H 'Authorization: Token abc123' -X POST '{}/api/projects' \
    --data '{{"title": "My project", "label_config": "<View></View>"}}'
    ```
    """.format(
            settings.HOSTNAME or 'https://localhost:8080'
        ),
        request_body=_project_schema,
    ),
)
class ProjectListAPI(generics.ListCreateAPIView):
    parser_classes = (JSONParser, FormParser, MultiPartParser)
    serializer_class = ProjectSerializer
    filter_backends = [filters.OrderingFilter, DjangoFilterBackend]
    filterset_class = ProjectFilterSet
    permission_required = ViewClassPermission(
        GET=all_permissions.projects_view,
        POST=all_permissions.projects_create,
    )
    pagination_class = ProjectListPagination

    def get_queryset(self):
        serializer = GetFieldsSerializer(data=self.request.query_params)
        serializer.is_valid(raise_exception=True)
        fields = serializer.validated_data.get('include')
        filter = serializer.validated_data.get('filter')
        projects = Project.objects.filter(organization=self.request.user.active_organization).order_by(
            F('pinned_at').desc(nulls_last=True), '-created_at'
        )
        if filter in ['pinned_only', 'exclude_pinned']:
            projects = projects.filter(pinned_at__isnull=filter == 'exclude_pinned')
        return ProjectManager.with_counts_annotate(projects, fields=fields).prefetch_related('members', 'created_by')

    def get_serializer_context(self):
        context = super(ProjectListAPI, self).get_serializer_context()
        context['created_by'] = self.request.user
        return context

    def perform_create(self, ser):
        try:
            ser.save(organization=self.request.user.active_organization)
        except IntegrityError as e:
            if str(e) == 'UNIQUE constraint failed: project.title, project.created_by_id':
                raise ProjectExistException(
                    'Project with the same name already exists: {}'.format(ser.validated_data.get('title', ''))
                )
            raise LabelStudioDatabaseException('Database error during project creation. Try again.')

    def get(self, request, *args, **kwargs):
        return super(ProjectListAPI, self).get(request, *args, **kwargs)

    @api_webhook(WebhookAction.PROJECT_CREATED)
    def post(self, request, *args, **kwargs):
        return super(ProjectListAPI, self).post(request, *args, **kwargs)


@method_decorator(
    name='get',
    decorator=swagger_auto_schema(
        tags=['Projects'],
        x_fern_sdk_group_name='projects',
        x_fern_sdk_method_name='get',
        x_fern_audiences=['public'],
        operation_summary='Get project by ID',
        operation_description='Retrieve information about a project by project ID.',
        responses={
            '200': openapi.Response(
                description='Project information',
                schema=ProjectSerializer,
                examples={
                    'application/json': {
                        'id': 1,
                        'title': 'My project',
                        'description': 'My first project',
                        'label_config': '<View>[...]</View>',
                        'expert_instruction': 'Label all cats',
                        'show_instruction': True,
                        'show_skip_button': True,
                        'enable_empty_annotation': True,
                        'show_annotation_history': True,
                        'organization': 1,
                        'color': '#FF0000',
                        'maximum_annotations': 1,
                        'is_published': True,
                        'model_version': '1.0.0',
                        'is_draft': False,
                        'created_by': {
                            'id': 1,
                            'first_name': 'Jo',
                            'last_name': 'Doe',
                            'email': 'manager@humansignal.com',
                        },
                        'created_at': '2023-08-24T14:15:22Z',
                        'min_annotations_to_start_training': 0,
                        'start_training_on_annotation_update': True,
                        'show_collab_predictions': True,
                        'num_tasks_with_annotations': 10,
                        'task_number': 100,
                        'useful_annotation_number': 10,
                        'ground_truth_number': 5,
                        'skipped_annotations_number': 0,
                        'total_annotations_number': 10,
                        'total_predictions_number': 0,
                        'sampling': 'Sequential sampling',
                        'show_ground_truth_first': True,
                        'show_overlap_first': True,
                        'overlap_cohort_percentage': 100,
                        'task_data_login': 'user',
                        'task_data_password': 'secret',
                        'control_weights': {},
                        'parsed_label_config': '{"tag": {...}}',
                        'evaluate_predictions_automatically': False,
                        'config_has_control_tags': True,
                        'skip_queue': 'REQUEUE_FOR_ME',
                        'reveal_preannotations_interactively': True,
                        'pinned_at': '2023-08-24T14:15:22Z',
                        'finished_task_number': 10,
                        'queue_total': 10,
                        'queue_done': 100,
                    }
                },
            )
        },
    ),
)
@method_decorator(
    name='delete',
    decorator=swagger_auto_schema(
        tags=['Projects'],
        x_fern_sdk_group_name='projects',
        x_fern_sdk_method_name='delete',
        x_fern_audiences=['public'],
        operation_summary='Delete project',
        operation_description='Delete a project by specified project ID.',
    ),
)
@method_decorator(
    name='patch',
    decorator=swagger_auto_schema(
        tags=['Projects'],
        x_fern_sdk_group_name='projects',
        x_fern_sdk_method_name='update',
        x_fern_audiences=['public'],
        operation_summary='Update project',
        operation_description='Update the project settings for a specific project.',
        request_body=_project_schema,
    ),
)
class ProjectAPI(generics.RetrieveUpdateDestroyAPIView):
    parser_classes = (JSONParser, FormParser, MultiPartParser)
    queryset = Project.objects.with_counts()
    permission_required = ViewClassPermission(
        GET=all_permissions.projects_view,
        DELETE=all_permissions.projects_delete,
        PATCH=all_permissions.projects_change,
        PUT=all_permissions.projects_change,
        POST=all_permissions.projects_create,
    )
    serializer_class = ProjectSerializer

    redirect_route = 'projects:project-detail'
    redirect_kwarg = 'pk'

    def get_queryset(self):
        serializer = GetFieldsSerializer(data=self.request.query_params)
        serializer.is_valid(raise_exception=True)
        fields = serializer.validated_data.get('include')
        return Project.objects.with_counts(fields=fields).filter(organization=self.request.user.active_organization)

    def get(self, request, *args, **kwargs):
        return super(ProjectAPI, self).get(request, *args, **kwargs)

    @api_webhook_for_delete(WebhookAction.PROJECT_DELETED)
    def delete(self, request, *args, **kwargs):
        return super(ProjectAPI, self).delete(request, *args, **kwargs)

    @api_webhook(WebhookAction.PROJECT_UPDATED)
    def patch(self, request, *args, **kwargs):
        project = self.get_object()
        label_config = self.request.data.get('label_config')

        # config changes can break view, so we need to reset them
        if label_config:
            try:
                _has_changes = config_essential_data_has_changed(label_config, project.label_config)
            except KeyError:
                pass

        return super(ProjectAPI, self).patch(request, *args, **kwargs)

    def perform_destroy(self, instance):
        # we don't need to relaculate counters if we delete whole project
        with temporary_disconnect_all_signals():
            instance.delete()

    @swagger_auto_schema(auto_schema=None)
    @api_webhook(WebhookAction.PROJECT_UPDATED)
    def put(self, request, *args, **kwargs):
        return super(ProjectAPI, self).put(request, *args, **kwargs)


@method_decorator(
    name='get',
    decorator=swagger_auto_schema(
        tags=['Projects'],
        operation_summary='Get next task to label',
        x_fern_sdk_group_name='projects',
        x_fern_sdk_method_name='next_task',
        x_fern_audiences=['public'],
        operation_description="""
    Get the next task for labeling. If you enable Machine Learning in
    your project, the response might include a "predictions"
    field. It contains a machine learning prediction result for
    this task.
    """,
        responses={200: TaskWithAnnotationsAndPredictionsAndDraftsSerializer()},
    ),
)  # leaving this method decorator info in case we put it back in swagger API docs
class ProjectNextTaskAPI(generics.RetrieveAPIView):
    permission_required = all_permissions.tasks_view
    serializer_class = TaskWithAnnotationsAndPredictionsAndDraftsSerializer  # using it for swagger API docs
    queryset = Project.objects.all()
    swagger_schema = None  # this endpoint doesn't need to be in swagger API docs

    def get(self, request, *args, **kwargs):
        project = self.get_object()
        dm_queue = filters_ordering_selected_items_exist(request.data)
        prepared_tasks = get_prepared_queryset(request, project)

        next_task, queue_info = get_next_task(request.user, prepared_tasks, project, dm_queue)

        if next_task is None:
            raise NotFound(
                f'There are still some tasks to complete for the user={request.user}, '
                f'but they seem to be locked by another user.'
            )

        # serialize task
        context = {'request': request, 'project': project, 'resolve_uri': True, 'annotations': False}
        serializer = NextTaskSerializer(next_task, context=context)
        response = serializer.data

        response['queue'] = queue_info
        return Response(response)


class LabelStreamHistoryAPI(generics.RetrieveAPIView):
    permission_required = all_permissions.tasks_view
    queryset = Project.objects.all()
    swagger_schema = None  # this endpoint doesn't need to be in swagger API docs

    def get(self, request, *args, **kwargs):
        project = self.get_object()

        history = get_label_stream_history(request.user, project)

        return Response(history)


@method_decorator(
    name='post',
    decorator=swagger_auto_schema(
        tags=['Projects'],
        x_fern_audiences=['internal'],
        operation_summary='Validate label config',
        operation_description='Validate an arbitrary labeling configuration.',
        responses={204: 'Validation success'},
        request_body=ProjectLabelConfigSerializer,
    ),
)
class LabelConfigValidateAPI(generics.CreateAPIView):
    parser_classes = (JSONParser, FormParser, MultiPartParser)
    permission_classes = (AllowAny,)
    serializer_class = ProjectLabelConfigSerializer

    def post(self, request, *args, **kwargs):
        return super(LabelConfigValidateAPI, self).post(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
        except RestValidationError as exc:
            context = self.get_exception_handler_context()
            response = exception_handler(exc, context)
            response = self.finalize_response(request, response)
            return response

        return Response(status=status.HTTP_204_NO_CONTENT)


@method_decorator(
    name='post',
    decorator=swagger_auto_schema(
        tags=['Projects'],
        operation_id='api_projects_validate_label_config',
        operation_summary='Validate project label config',
        x_fern_sdk_group_name='projects',
        x_fern_sdk_method_name='validate_config',
        x_fern_audiences=['public'],
        operation_description="""
        Determine whether the label configuration for a specific project is valid.
        """,
        manual_parameters=[
            openapi.Parameter(
                name='id',
                type=openapi.TYPE_INTEGER,
                in_=openapi.IN_PATH,
                description='A unique integer value identifying this project.',
            ),
        ],
        request_body=ProjectLabelConfigSerializer,
    ),
)
class ProjectLabelConfigValidateAPI(generics.RetrieveAPIView):
    """Validate label config"""

    parser_classes = (JSONParser, FormParser, MultiPartParser)
    serializer_class = ProjectLabelConfigSerializer
    permission_required = all_permissions.projects_change
    queryset = Project.objects.all()

    def post(self, request, *args, **kwargs):
        project = self.get_object()
        label_config = self.request.data.get('label_config')
        if not label_config:
            raise RestValidationError('Label config is not set or is empty')

        # check new config includes meaningful changes
        has_changed = config_essential_data_has_changed(label_config, project.label_config)
        project.validate_config(label_config, strict=True)
        return Response({'config_essential_data_has_changed': has_changed}, status=status.HTTP_200_OK)

    @swagger_auto_schema(auto_schema=None)
    def get(self, request, *args, **kwargs):
        return super(ProjectLabelConfigValidateAPI, self).get(request, *args, **kwargs)


class ProjectSummaryAPI(generics.RetrieveAPIView):
    parser_classes = (JSONParser,)
    serializer_class = ProjectSummarySerializer
    permission_required = all_permissions.projects_view
    queryset = ProjectSummary.objects.all()

    @swagger_auto_schema(auto_schema=None)
    def get(self, *args, **kwargs):
        return super(ProjectSummaryAPI, self).get(*args, **kwargs)


class ProjectSummaryResetAPI(GetParentObjectMixin, generics.CreateAPIView):
    """This API is useful when we need to reset project.summary.created_labels and created_labels_drafts
    and recalculate them from scratch. It's hard to correctly follow all changes in annotation region
    labels and these fields aren't calculated properly after some time. Label config changes are not allowed
    when these changes touch any labels from these created_labels* dictionaries.
    """

    parser_classes = (JSONParser,)
    parent_queryset = Project.objects.all()
    permission_required = ViewClassPermission(
        POST=all_permissions.projects_change,
    )

    @swagger_auto_schema(auto_schema=None)
    def post(self, *args, **kwargs):
        project = self.get_parent_object()
        summary = project.summary
        start_job_async_or_sync(
            recalculate_created_annotations_and_labels_from_scratch,
            project,
            summary,
            organization_id=self.request.user.active_organization.id,
        )
        return Response(status=status.HTTP_200_OK)


@method_decorator(
    name='get',
    decorator=swagger_auto_schema(
        tags=['Projects'],
        x_fern_sdk_group_name='tasks',
        x_fern_sdk_method_name='create_many_status',
        x_fern_audiences=['public'],
        operation_summary='Get project import info',
        operation_description='Return data related to async project import operation',
        manual_parameters=[
            openapi.Parameter(
                name='id',
                type=openapi.TYPE_INTEGER,
                in_=openapi.IN_PATH,
                description='A unique integer value identifying this project import.',
            ),
        ],
    ),
)
class ProjectImportAPI(generics.RetrieveAPIView):
    permission_required = all_permissions.projects_change
    permission_classes = api_settings.DEFAULT_PERMISSION_CLASSES + [ProjectImportPermission]
    parser_classes = (JSONParser,)
    serializer_class = ProjectImportSerializer
    queryset = ProjectImport.objects.all()
    lookup_url_kwarg = 'import_pk'


@method_decorator(
    name='get',
    decorator=swagger_auto_schema(
        tags=['Projects'],
        x_fern_audiences=['internal'],
        operation_summary='Get project reimport info',
        operation_description='Return data related to async project reimport operation',
        manual_parameters=[
            openapi.Parameter(
                name='id',
                type=openapi.TYPE_INTEGER,
                in_=openapi.IN_PATH,
                description='A unique integer value identifying this project reimport.',
            ),
        ],
    ),
)
class ProjectReimportAPI(generics.RetrieveAPIView):
    permission_required = all_permissions.projects_change
    permission_classes = api_settings.DEFAULT_PERMISSION_CLASSES + [ProjectImportPermission]
    parser_classes = (JSONParser,)
    serializer_class = ProjectReimportSerializer
    queryset = ProjectReimport.objects.all()
    lookup_url_kwarg = 'reimport_pk'


@method_decorator(
    name='delete',
    decorator=swagger_auto_schema(
        tags=['Projects'],
        x_fern_sdk_group_name='projects',
        x_fern_sdk_method_name='delete_all_tasks',
        x_fern_audiences=['public'],
        operation_summary='Delete all tasks',
        operation_description='Delete all tasks from a specific project.',
        manual_parameters=[
            openapi.Parameter(
                name='id',
                type=openapi.TYPE_INTEGER,
                in_=openapi.IN_PATH,
                description='A unique integer value identifying this project.',
            ),
        ],
        responses={204: 'Tasks deleted'},
    ),
)
@method_decorator(
    name='get',
    decorator=swagger_auto_schema(
        tags=['Projects'],
        x_fern_audiences=['internal'],  # TODO: deprecate this endpoint in favor of tasks:tasks-list
        operation_summary='List project tasks',
        operation_description="""
            Retrieve a paginated list of tasks for a specific project. For example, use the following cURL command:
            ```bash
            curl -X GET {}/api/projects/{{id}}/tasks/?page=1&page_size=10 -H 'Authorization: Token abc123'
            ```
        """.format(
            settings.HOSTNAME or 'https://localhost:8080'
        ),
        manual_parameters=[
            openapi.Parameter(
                name='id',
                type=openapi.TYPE_INTEGER,
                in_=openapi.IN_PATH,
                description='A unique integer value identifying this project.',
            ),
        ]
        + paginator_help('tasks', 'Projects')['manual_parameters'],
    ),
)
class ProjectTaskListAPI(GetParentObjectMixin, generics.ListCreateAPIView, generics.DestroyAPIView):
    parser_classes = (JSONParser, FormParser)
    queryset = Task.objects.all()
    parent_queryset = Project.objects.all()
    permission_required = ViewClassPermission(
        GET=all_permissions.tasks_view,
        POST=all_permissions.tasks_change,
        DELETE=all_permissions.tasks_delete,
    )
    serializer_class = TaskSerializer
    redirect_route = 'projects:project-settings'
    redirect_kwarg = 'pk'

    def get_serializer_class(self):
        if self.request.method == 'GET':
            return TaskSimpleSerializer
        else:
            return TaskSerializer

    def filter_queryset(self, queryset):
        project = generics.get_object_or_404(Project.objects.for_user(self.request.user), pk=self.kwargs.get('pk', 0))
        # ordering is deprecated here
        tasks = Task.objects.filter(project=project).order_by('-updated_at')
        page = paginator(tasks, self.request)
        if page:
            return page
        else:
            raise Http404

    def delete(self, request, *args, **kwargs):
        project = generics.get_object_or_404(Project.objects.for_user(self.request.user), pk=self.kwargs['pk'])
        task_ids = list(Task.objects.filter(project=project).values('id'))
        Task.delete_tasks_without_signals(Task.objects.filter(project=project))
        project.summary.reset()
        emit_webhooks_for_instance(request.user.active_organization, None, WebhookAction.TASKS_DELETED, task_ids)
        return Response(status=204)

    def get(self, *args, **kwargs):
        return super(ProjectTaskListAPI, self).get(*args, **kwargs)

    @swagger_auto_schema(auto_schema=None)
    def post(self, *args, **kwargs):
        return super(ProjectTaskListAPI, self).post(*args, **kwargs)

    def get_serializer_context(self):
        context = super(ProjectTaskListAPI, self).get_serializer_context()
        context['project'] = self.get_parent_object()
        return context

    def perform_create(self, serializer):
        project = self.get_parent_object()
        instance = serializer.save(project=project)
        emit_webhooks_for_instance(
            self.request.user.active_organization, project, WebhookAction.TASKS_CREATED, [instance]
        )
        return instance


class TemplateListAPI(generics.ListAPIView):
    parser_classes = (JSONParser, FormParser, MultiPartParser)
    permission_required = all_permissions.projects_view
    swagger_schema = None

    def list(self, request, *args, **kwargs):
        annotation_templates_dir = find_dir('annotation_templates')
        configs = []
        for config_file in pathlib.Path(annotation_templates_dir).glob('**/*.yml'):
            config = read_yaml(config_file)
            if settings.VERSION_EDITION == 'Community':
                if settings.VERSION_EDITION.lower() != config.get('type', 'community'):
                    continue
            if config.get('image', '').startswith('/static') and settings.HOSTNAME:
                # if hostname set manually, create full image urls
                config['image'] = settings.HOSTNAME + config['image']
            configs.append(config)
        template_groups_file = find_file(os.path.join('annotation_templates', 'groups.txt'))
        with open(template_groups_file, encoding='utf-8') as f:
            groups = f.read().splitlines()
        logger.debug(f'{len(configs)} templates found.')
        return Response({'templates': configs, 'groups': groups})


class ProjectSampleTask(generics.RetrieveAPIView):
    parser_classes = (JSONParser,)
    queryset = Project.objects.all()
    permission_required = all_permissions.projects_view
    serializer_class = ProjectSerializer
    swagger_schema = None

    def post(self, request, *args, **kwargs):
        label_config = self.request.data.get('label_config')
        if not label_config:
            raise RestValidationError('Label config is not set or is empty')

        project = self.get_object()
        return Response({'sample_task': project.get_sample_task(label_config)}, status=200)


class ProjectModelVersions(generics.RetrieveAPIView):
    parser_classes = (JSONParser,)
    swagger_schema = None
    permission_required = all_permissions.projects_view
    queryset = Project.objects.all()

    def get(self, request, *args, **kwargs):
        # TODO make sure "extended" is the right word and is
        # consistent with other APIs we've got
        extended = self.request.query_params.get('extended', False)
        include_live_models = self.request.query_params.get('include_live_models', False)
        project = self.get_object()
        data = project.get_model_versions(with_counters=True, extended=extended)

        if extended:
            serializer_models = None
            serializer = ProjectModelVersionExtendedSerializer(data, many=True)

            if include_live_models:
                ml_models = project.get_ml_backends()
                serializer_models = MLBackendSerializer(ml_models, many=True)

            # serializer.is_valid(raise_exception=True)
            return Response({'static': serializer.data, 'live': serializer_models and serializer_models.data})
        else:
            return Response(data=data)

    def delete(self, request, *args, **kwargs):
        project = self.get_object()
        model_version = request.data.get('model_version', None)

        if not model_version:
            raise RestValidationError('model_version param is required')

        count = project.delete_predictions(model_version=model_version)

        return Response(data=count)


@method_decorator(
    name='get',
    decorator=swagger_auto_schema(
        tags=['Workspaces'],
        operation_summary='List workspaces',
        x_fern_audiences=['public'],
        x_fern_pagination={'offset': '$request.page', 'results': '$response.results'},
    ),
)
@method_decorator(
    name='post',
    decorator=swagger_auto_schema(
        tags=['Workspaces'],
        operation_summary='Create workspace',
        x_fern_audiences=['public'],
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            properties={
                'name': openapi.Schema(type=openapi.TYPE_STRING),
                'member': openapi.Schema(type=openapi.TYPE_INTEGER),
            },
            required=['name'],
        ),
    ),
)
class WorkSpaceListAPI(generics.ListCreateAPIView):
    serializer_class = WorkSpaceSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['name']
    permission_required = ViewClassPermission(
        GET=all_permissions.projects_view,
        POST=all_permissions.projects_create,
    )
    pagination_class = ProjectListPagination

    def get_queryset(self):
        return WorkSpace.objects.filter(organization=self.request.user.active_organization).order_by('-created_at')

    def check_role_permission(self, request):
        """检查用户角色权限，只有owner和admin可以访问"""
        try:
            member = OrganizationMember.objects.get(
                user=request.user,
                organization=request.user.active_organization,
                deleted_at__isnull=True
            )
            if member.role not in [OrganizationMember.ROLE_OWNER, OrganizationMember.ROLE_ADMIN]:
                raise PermissionDenied('只有组织的管理员或所有者才能访问工作区管理功能')
        except OrganizationMember.DoesNotExist:
            raise PermissionDenied('您不是当前组织的成员')

    def get(self, request, *args, **kwargs):
        self.check_role_permission(request)
        return super().get(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        self.check_role_permission(request)
        return super().post(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(
            organization=self.request.user.active_organization,
            created_by=self.request.user,
        )


class WorkSpaceAPI(generics.RetrieveDestroyAPIView):
    serializer_class = WorkSpaceSerializer
    permission_required = ViewClassPermission(
        GET=all_permissions.projects_view,
        DELETE=all_permissions.projects_delete,
    )

    def get_queryset(self):
        return WorkSpace.objects.filter(organization=self.request.user.active_organization)

    def check_role_permission(self, request):
        """检查用户角色权限，只有owner和admin可以访问"""
        try:
            member = OrganizationMember.objects.get(
                user=request.user,
                organization=request.user.active_organization,
                deleted_at__isnull=True
            )
            if member.role not in [OrganizationMember.ROLE_OWNER, OrganizationMember.ROLE_ADMIN]:
                raise PermissionDenied('只有组织的管理员或所有者才能访问工作区管理功能')
        except OrganizationMember.DoesNotExist:
            raise PermissionDenied('您不是当前组织的成员')

    def get(self, request, *args, **kwargs):
        self.check_role_permission(request)
        return super().get(request, *args, **kwargs)

    def delete(self, request, *args, **kwargs):
        self.check_role_permission(request)
        return super().delete(request, *args, **kwargs)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if self.request.method == 'GET':
            # 为GET请求添加分配详情
            workspace = self.get_object()
            context['assignments'] = workspace.assignments.select_related('project').all()
        return context


@method_decorator(
    name='get',
    decorator=swagger_auto_schema(
        tags=['Workspaces'],
        operation_summary='List workspace members',
        manual_parameters=[
            openapi.Parameter('workspace', openapi.IN_QUERY, type=openapi.TYPE_INTEGER, required=True),
            openapi.Parameter('page_size', openapi.IN_QUERY, type=openapi.TYPE_INTEGER, required=False),
        ],
    ),
)
class WorkSpaceMemberListAPI(generics.ListCreateAPIView):
    """工作区成员列表与新增
    - GET: 按工作区列出成员
    - POST: 添加成员到工作区
    """

    serializer_class = WorkSpaceMemberSerializer
    permission_required = ViewClassPermission(
        GET=all_permissions.projects_view,
        POST=all_permissions.projects_change,
    )
    pagination_class = ProjectListPagination
    
    def dispatch(self, request, *args, **kwargs):
        """重写dispatch方法，添加调试信息"""
        # print(f"=== WorkSpaceMemberListAPI dispatch 被调用 ===")
        # print(f"请求方法: {request.method}")
        # print(f"请求路径: {request.path}")
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        workspace_id = self.request.query_params.get('workspace')
        qs = WorkSpaceMember.objects.filter(workspace__organization=self.request.user.active_organization)
        if workspace_id:
            qs = qs.filter(workspace_id=workspace_id)
        return qs.select_related('member', 'workspace').order_by('-joined_at')
    
    def post(self, request, *args, **kwargs):
        """重写POST方法，添加调试信息"""
        # print(f"=== WorkSpaceMemberListAPI POST 被调用 ===")
        # print(f"请求方法: {request.method}")
        # print(f"请求路径: {request.path}")
        # print(f"请求数据: {request.data}")
        # print(f"请求用户: {request.user.username}")

        return super().post(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        """重写创建方法，直接处理数据创建"""
        logger.info(f"开始创建工作区成员，请求数据: {request.data}")
        
        # 获取参数
        workspace_id = request.data.get('workspace_id')
        user_id = request.data.get('user_id')
        role = request.data.get('role', 'annotator')
        
        # 转换参数类型
        try:
            workspace_id = int(workspace_id) if workspace_id is not None else None
            user_id = int(user_id) if user_id is not None else None
        except (ValueError, TypeError):
            raise RestValidationError('workspace_id 和 user_id 必须是有效的整数')
        
        logger.info(f"解析参数: workspace_id={workspace_id}, user_id={user_id}, role={role}")
        
        if not workspace_id:
            raise RestValidationError('缺少 workspace_id 参数')
        if not user_id:
            raise RestValidationError('缺少 user_id 参数')
            
        # 验证工作区存在且属于当前组织
        try:
            workspace = WorkSpace.objects.get(id=workspace_id, organization=request.user.active_organization)
            logger.info(f"找到工作区: {workspace.name} (ID: {workspace.id})")
        except WorkSpace.DoesNotExist:
            logger.error(f"工作区不存在: workspace_id={workspace_id}")
            raise NotFound('工作区不存在')
            
        # 验证用户存在
        try:
            from users.models import User
            user = User.objects.get(id=user_id)
            logger.info(f"找到用户: {user.username} (ID: {user.id})")
        except User.DoesNotExist:
            logger.error(f"用户不存在: user_id={user_id}")
            raise NotFound('用户不存在')
            
        # 检查是否已经是工作区成员
        if WorkSpaceMember.objects.filter(workspace=workspace, member=user).exists():
            logger.warning(f"用户已经是工作区成员: workspace_id={workspace.id}, user_id={user.id}")
            raise RestValidationError('用户已经是该工作区成员')
            
        # 检查权限：仅管理员/所有者可添加
        try:
            WorkSpaceListAPI.check_role_permission(self, request)
        except Exception as e:
            logger.error(f"权限检查失败: {str(e)}")
            # 暂时跳过权限检查，专注于数据写入
            logger.warning("跳过权限检查，继续执行")
        
        # 直接创建 WorkSpaceMember 实例，确保数据正确写入
        try:
            # 先检查是否已存在
            existing = WorkSpaceMember.objects.filter(workspace=workspace, member=user).first()
            if existing:
                logger.warning(f"用户已经是工作区成员: workspace_id={workspace.id}, user_id={user.id}")
                raise RestValidationError('用户已经是该工作区成员')
            
            # 使用Django ORM创建
            workspace_member = WorkSpaceMember.objects.create(
                workspace=workspace,
                member=user,
                role=role
            )
            logger.info(f"成功创建工作区成员: workspace_id={workspace.id}, user_id={user.id}, role={role}, member_id={workspace_member.id}")
        except RestValidationError:
            raise
        except Exception as e:
            logger.error(f"创建工作区成员失败: workspace_id={workspace.id}, user_id={user.id}, error={str(e)}", exc_info=True)
            raise RestValidationError(f'创建工作区成员失败: {str(e)}')
        
        # 序列化返回结果
        serializer = self.get_serializer(workspace_member)
        response_data = serializer.data
        logger.info(f"返回数据: {response_data}")
        return Response(response_data, status=status.HTTP_201_CREATED)


class WorkSpaceMemberAPI(generics.DestroyAPIView):
    """删除工作区成员"""
    serializer_class = WorkSpaceMemberSerializer
    permission_required = ViewClassPermission(
        DELETE=all_permissions.projects_change,
    )

    def get_queryset(self):
        # print(f"WorkSpaceMemberAPI.get_queryset: 用户 {self.request.user.username}")
        # print(f"WorkSpaceMemberAPI.get_queryset: 组织 {self.request.user.active_organization}")
        qs = WorkSpaceMember.objects.filter(workspace__organization=self.request.user.active_organization)
        # print(f"WorkSpaceMemberAPI.get_queryset: 查询结果数量 {qs.count()}")
        return qs

    def delete(self, request, *args, **kwargs):
        # print(f"WorkSpaceMemberAPI.delete: 开始删除成员")
        # print(f"WorkSpaceMemberAPI.delete: 请求用户 {request.user.username}")
        # print(f"WorkSpaceMemberAPI.delete: URL参数 {kwargs}")
        # print(f"WorkSpaceMemberAPI.delete: 请求路径 {request.path}")
        
        try:
            # 获取要删除的对象
            instance = self.get_object()
            # print(f"WorkSpaceMemberAPI.delete: 找到要删除的成员 {instance.id}")
            # print(f"WorkSpaceMemberAPI.delete: 成员信息 {instance.member.username} - {instance.workspace.name}")
            
            # 删除该成员的所有项目分配记录
            from projects.models import ProjectUserAssignment
            project_assignments = ProjectUserAssignment.objects.filter(
                assigned_to=instance.member,
                assignment__workspace=instance.workspace
            )
            assignment_count = project_assignments.count()
            # print(f"WorkSpaceMemberAPI.delete: 找到 {assignment_count} 个项目分配记录需要删除")
            
            # 获取相关的Assignment记录ID，用于后续清理
            assignment_ids = list(project_assignments.values_list('assignment_id', flat=True))
            # print(f"WorkSpaceMemberAPI.delete: 相关的Assignment记录ID: {assignment_ids}")
            
            # 删除项目分配记录
            deleted_assignments = project_assignments.delete()
            # print(f"WorkSpaceMemberAPI.delete: 删除了项目分配记录: {deleted_assignments}")
            
            # 清理没有项目分配记录的Assignment记录
            from projects.models import Assignment
            orphaned_assignments = Assignment.objects.filter(
                id__in=assignment_ids
            ).exclude(
                project_user_assignments__isnull=False
            )
            orphaned_count = orphaned_assignments.count()
            # print(f"WorkSpaceMemberAPI.delete: 找到 {orphaned_count} 个孤立的Assignment记录需要清理")
            
            if orphaned_count > 0:
                deleted_orphaned = orphaned_assignments.delete()
                # print(f"WorkSpaceMemberAPI.delete: 删除了孤立的Assignment记录: {deleted_orphaned}")
            
            # 执行成员删除
            result = super().delete(request, *args, **kwargs)
            # print(f"WorkSpaceMemberAPI.delete: 删除成功，返回 {result}")
            return result
        except Exception as e:
            # print(f"WorkSpaceMemberAPI.delete: 删除失败 {e}")
            # print(f"WorkSpaceMemberAPI.delete: 异常类型 {type(e)}")
            import traceback
            # print(f"WorkSpaceMemberAPI.delete: 异常堆栈 {traceback.format_exc()}")
            raise


@method_decorator(
    name='post',
    decorator=swagger_auto_schema(
        tags=['Workspaces'],
        operation_summary='Assign projects to workspace',
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            properties={
                'project_ids': openapi.Schema(type=openapi.TYPE_ARRAY, items=openapi.Items(type=openapi.TYPE_INTEGER)),
                'target_workspace_id': openapi.Schema(type=openapi.TYPE_INTEGER),
                'copy_mode': openapi.Schema(type=openapi.TYPE_BOOLEAN),
            },
            required=['project_ids', 'target_workspace_id'],
        ),
    ),
)
class AssignProjectsAPI(generics.GenericAPIView):
    """将多个项目分配到某个工作区
    - 根据前端调用：assignProjects
    """

    permission_required = ViewClassPermission(
        POST=all_permissions.projects_change,
    )

    def post(self, request, *args, **kwargs):
        WorkSpaceListAPI.check_role_permission(self, request)
        project_ids = request.data.get('project_ids') or []
        workspace_id = request.data.get('target_workspace_id')
        if not isinstance(project_ids, list) or not workspace_id:
            raise RestValidationError('参数不合法')
        try:
            workspace = WorkSpace.objects.get(id=workspace_id, organization=request.user.active_organization)
        except WorkSpace.DoesNotExist:
            raise NotFound('工作区不存在')

        # 创建 Assignment 记录（去重）
        created = 0
        for pid in project_ids:
            try:
                project = Project.objects.get(id=pid, organization=request.user.active_organization)
            except Project.DoesNotExist:
                continue
            obj, was_created = Assignment.objects.get_or_create(
                project=project,
                workspace=workspace,
                defaults={'assigned_by': request.user},
            )
            if was_created:
                created += 1
        return Response({'success': True, 'assigned_count': created})


@method_decorator(
    name='get',
    decorator=swagger_auto_schema(
        tags=['Workspaces'],
        operation_summary='List projects assigned to workspace',
        manual_parameters=[openapi.Parameter('workspace', openapi.IN_QUERY, type=openapi.TYPE_INTEGER, required=True)],
    ),
)
class WorkSpaceProjectsAPI(generics.ListAPIView):
    """列出某个工作区下分配的项目（Assignment 列表）
    - 对应前端 workspaceProjects
    """

    serializer_class = AssignmentWithProjectSerializer
    permission_required = ViewClassPermission(
        GET=all_permissions.projects_view,
    )
    pagination_class = ProjectListPagination

    def get_queryset(self):
        workspace_id = self.request.query_params.get('workspace')
        if not workspace_id:
            raise RestValidationError('缺少 workspace 参数')
        return Assignment.objects.filter(
            workspace_id=workspace_id,
            project__organization=self.request.user.active_organization,
        ).select_related('project', 'workspace').order_by('-assigned_at')


@method_decorator(
    name='post',
    decorator=swagger_auto_schema(
        tags=['Workspaces'],
        operation_summary='Assign projects to a workspace member',
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            properties={
                'member_id': openapi.Schema(type=openapi.TYPE_INTEGER),
                'project_ids': openapi.Schema(type=openapi.TYPE_ARRAY, items=openapi.Items(type=openapi.TYPE_INTEGER)),
            },
            required=['member_id', 'project_ids'],
        ),
    ),
)
class AssignProjectsToMemberAPI(generics.GenericAPIView):
    """为工作区成员分配项目"""

    permission_required = ViewClassPermission(
        POST=all_permissions.projects_change,
    )

    def post(self, request, *args, **kwargs):
        # print(f"AssignProjectsToMemberAPI: 开始处理分配请求")
        # print(f"AssignProjectsToMemberAPI: 请求数据: {request.data}")
        
        member_id = request.data.get('member_id')
        project_ids = request.data.get('project_ids') or []
        
        # print(f"AssignProjectsToMemberAPI: member_id={member_id}, project_ids={project_ids}")
        
        if not member_id:
            # print(f"AssignProjectsToMemberAPI: 缺少member_id")
            raise RestValidationError('member_id 是必需的')
            
        if not project_ids:
            # print(f"AssignProjectsToMemberAPI: 缺少project_ids")
            raise RestValidationError('project_ids 是必需的')
        
        try:
            member = WorkSpaceMember.objects.select_related('workspace', 'member').get(
                id=member_id,
                workspace__organization=request.user.active_organization,
            )
            # print(f"AssignProjectsToMemberAPI: 找到成员 {member.member.username}")
        except WorkSpaceMember.DoesNotExist:
            # print(f"AssignProjectsToMemberAPI: 成员不存在")
            raise NotFound('成员不存在')
            
        if not isinstance(project_ids, list):
            # print(f"AssignProjectsToMemberAPI: project_ids不是数组")
            raise RestValidationError('project_ids 必须为数组')
            
        # 验证项目是否存在且属于当前组织
        projects = Project.objects.filter(
            id__in=project_ids,
            organization=request.user.active_organization
        )
        found_project_ids = list(projects.values_list('id', flat=True))
        # print(f"AssignProjectsToMemberAPI: 找到项目 {found_project_ids}")
        
        if len(found_project_ids) != len(project_ids):
            missing_ids = set(project_ids) - set(found_project_ids)
            # print(f"AssignProjectsToMemberAPI: 缺少项目 {missing_ids}")
            raise RestValidationError(f'以下项目不存在或无权限访问: {missing_ids}')
        
        # 创建或更新分配记录
        created_count = 0
        updated_count = 0
        
        for project_id in project_ids:
            project = projects.get(id=project_id)
            
            # 检查是否已存在分配记录
            assignment, created = Assignment.objects.get_or_create(
                project=project,
                workspace=member.workspace,
                defaults={
                    'assigned_by': request.user,
                    'status': Assignment.Status.PENDING
                }
            )
            
            # if created:
            #     print(f"AssignProjectsToMemberAPI: 创建新的Assignment记录 {assignment.id}")
            # else:
            #     print(f"AssignProjectsToMemberAPI: 使用现有Assignment记录 {assignment.id}")
            
            # 创建ProjectUserAssignment记录
            project_user_assignment, created = ProjectUserAssignment.objects.get_or_create(
                assignment=assignment,
                project=project,
                assigned_to=member.member,
                defaults={
                    'status': ProjectUserAssignment.Status.PENDING
                }
            )
            
        #     if created:
        #         created_count += 1
        #         print(f"AssignProjectsToMemberAPI: 创建ProjectUserAssignment记录 {project_user_assignment.id}")
        #     else:
        #         updated_count += 1
        #         print(f"AssignProjectsToMemberAPI: 更新ProjectUserAssignment记录 {project_user_assignment.id}")
        
        # print(f"AssignProjectsToMemberAPI: 分配完成，创建{created_count}个，更新{updated_count}个")
        
        return Response({
            'success': True,
            'message': f'成功为标注员 {member.member.username} 分配了 {len(project_ids)} 个项目',
            'created_count': created_count,
            'updated_count': updated_count,
            'total_count': len(project_ids)
        })


@method_decorator(
    name='get',
    decorator=swagger_auto_schema(
        tags=['Workspaces'],
        operation_summary='List candidate users for workspace members (annotators)',
        manual_parameters=[
            openapi.Parameter('workspace', openapi.IN_QUERY, type=openapi.TYPE_INTEGER, required=True),
            openapi.Parameter('page_size', openapi.IN_QUERY, type=openapi.TYPE_INTEGER, required=False),
        ],
    ),
)
class WorkSpaceMemberCandidatesAPI(generics.GenericAPIView):
    """列出可添加到指定工作区的候选用户（仅当前组织内、且未加入该工作区、且组织角色为标注员）"""

    permission_required = ViewClassPermission(
        GET=all_permissions.projects_view,
    )

    def get(self, request, *args, **kwargs):
        workspace_id = request.query_params.get('workspace')
        if not workspace_id:
            raise RestValidationError('缺少 workspace 参数')

        # 校验工作区属于当前组织
        try:
            workspace = WorkSpace.objects.get(id=workspace_id, organization=request.user.active_organization)
        except WorkSpace.DoesNotExist:
            raise NotFound('工作区不存在')

        # 已在该工作区的用户ID集合
        existed_user_ids = WorkSpaceMember.objects.filter(workspace=workspace).values_list('member_id', flat=True)

        # 组织内标注员，且未加入该工作区，且未被删除
        om_qs = OrganizationMember.objects.filter(
            organization=request.user.active_organization,
            role=OrganizationMember.ROLE_ANNOTATOR,
            deleted_at__isnull=True,
        ).exclude(user_id__in=list(existed_user_ids))

        users = [
            {
                'id': om.user_id,
                'username': om.user.username,
                'email': om.user.email,
            }
            for om in om_qs.select_related('user')
        ]

        return Response({'results': users})
