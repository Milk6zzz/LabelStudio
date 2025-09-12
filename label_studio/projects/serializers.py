"""This file and its contents are licensed under the Apache License 2.0. Please see the included NOTICE for copyright information and LICENSE for a copy of the license.
"""
import bleach
from constants import SAFE_HTML_ATTRIBUTES, SAFE_HTML_TAGS
from django.db.models import Q
from projects.models import Project, ProjectImport, ProjectManager, ProjectReimport, ProjectSummary, WorkSpace, Assignment, ProjectOnboarding, WorkSpaceMember
from rest_flex_fields import FlexFieldsModelSerializer
from rest_framework import serializers
from rest_framework.serializers import SerializerMethodField
from tasks.models import Task
from users.serializers import UserSimpleSerializer
from django.contrib.auth import get_user_model


class CreatedByFromContext:
    requires_context = True

    def __call__(self, serializer_field):
        return serializer_field.context.get('created_by')


class ProjectSerializer(FlexFieldsModelSerializer):
    """Serializer get numbers from project queryset annotation,
    make sure, that you use correct one(Project.objects.with_counts())
    """

    task_number = serializers.IntegerField(default=None, read_only=True, help_text='Total task number in project')
    total_annotations_number = serializers.IntegerField(
        default=None,
        read_only=True,
        help_text='Total annotations number in project including '
        'skipped_annotations_number and ground_truth_number.',
    )
    total_predictions_number = serializers.IntegerField(
        default=None,
        read_only=True,
        help_text='Total predictions number in project including '
        'skipped_annotations_number, ground_truth_number, and '
        'useful_annotation_number.',
    )
    useful_annotation_number = serializers.IntegerField(
        default=None,
        read_only=True,
        help_text='Useful annotation number in project not including '
        'skipped_annotations_number and ground_truth_number. '
        'Total annotations = annotation_number + '
        'skipped_annotations_number + ground_truth_number',
    )
    ground_truth_number = serializers.IntegerField(
        default=None, read_only=True, help_text='Honeypot annotation number in project'
    )
    skipped_annotations_number = serializers.IntegerField(
        default=None, read_only=True, help_text='Skipped by collaborators annotation number in project'
    )
    num_tasks_with_annotations = serializers.IntegerField(
        default=None, read_only=True, help_text='Tasks with annotations count'
    )

    created_by = UserSimpleSerializer(default=CreatedByFromContext(), help_text='Project owner')

    parsed_label_config = serializers.JSONField(
        default=None, read_only=True, help_text='JSON-formatted labeling configuration'
    )
    start_training_on_annotation_update = SerializerMethodField(
        default=None, read_only=False, help_text='Start model training after any annotations are submitted or updated'
    )
    config_has_control_tags = SerializerMethodField(
        default=None, read_only=True, help_text='Flag to detect is project ready for labeling'
    )
    finished_task_number = serializers.IntegerField(default=None, read_only=True, help_text='Finished tasks')

    queue_total = serializers.SerializerMethodField()
    queue_done = serializers.SerializerMethodField()

    @property
    def user_id(self):
        try:
            return self.context['request'].user.id
        except KeyError:
            return next(iter(self.context['user_cache']))

    @staticmethod
    def get_config_has_control_tags(project):
        return len(project.get_parsed_config()) > 0

    @staticmethod
    def get_parsed_label_config(project):
        return project.get_parsed_config()

    def get_start_training_on_annotation_update(self, instance):
        # FIXME: remake this logic with start_training_on_annotation_update
        return True if instance.min_annotations_to_start_training else False

    def to_internal_value(self, data):
        # FIXME: remake this logic with start_training_on_annotation_update
        initial_data = data
        data = super().to_internal_value(data)

        if 'start_training_on_annotation_update' in initial_data:
            data['min_annotations_to_start_training'] = int(initial_data['start_training_on_annotation_update'])

        if 'expert_instruction' in initial_data:
            data['expert_instruction'] = bleach.clean(
                initial_data['expert_instruction'], tags=SAFE_HTML_TAGS, attributes=SAFE_HTML_ATTRIBUTES
            )

        return data

    class Meta:
        model = Project
        extra_kwargs = {
            'memberships': {'required': False},
            'title': {'required': False},
            'created_by': {'required': False},
        }
        fields = [
            'id',
            'title',
            'description',
            'label_config',
            'expert_instruction',
            'show_instruction',
            'show_skip_button',
            'enable_empty_annotation',
            'show_annotation_history',
            'organization',
            'color',
            'maximum_annotations',
            'is_published',
            'model_version',
            'is_draft',
            'created_by',
            'created_at',
            'min_annotations_to_start_training',
            'start_training_on_annotation_update',
            'show_collab_predictions',
            'num_tasks_with_annotations',
            'task_number',
            'useful_annotation_number',
            'ground_truth_number',
            'skipped_annotations_number',
            'total_annotations_number',
            'total_predictions_number',
            'sampling',
            'show_ground_truth_first',
            'show_overlap_first',
            'overlap_cohort_percentage',
            'task_data_login',
            'task_data_password',
            'control_weights',
            'parsed_label_config',
            'evaluate_predictions_automatically',
            'config_has_control_tags',
            'skip_queue',
            'reveal_preannotations_interactively',
            'pinned_at',
            'finished_task_number',
            'queue_total',
            'queue_done',
        ]

    def validate_label_config(self, value):
        if self.instance is None:
            # No project created yet
            Project.validate_label_config(value)
        else:
            # Existing project is updated
            self.instance.validate_config(value)
        return value

    def validate_model_version(self, value):
        """Custom model_version validation"""
        p = self.instance

        # Only run the validation if model_version is about to change
        # and it contains a string
        if p is not None and p.model_version != value and value != '':
            # that model_version should either match live ml backend
            # or match version in predictions

            if p.ml_backends.filter(title=value).union(p.predictions.filter(project=p, model_version=value)).exists():
                return value
            else:
                raise serializers.ValidationError(
                    "Model version doesn't exist either as live model or as static predictions."
                )

        return value

    def update(self, instance, validated_data):
        if validated_data.get('show_collab_predictions') is False:
            instance.model_version = ''

        return super().update(instance, validated_data)

    def get_queue_total(self, project):
        remain = project.tasks.filter(
            Q(is_labeled=False) & ~Q(annotations__completed_by_id=self.user_id)
            | Q(annotations__completed_by_id=self.user_id)
        ).distinct()
        return remain.count()

    def get_queue_done(self, project):
        tasks_filter = {
            'project': project,
            'annotations__completed_by_id': self.user_id,
        }

        if project.skip_queue == project.SkipQueue.REQUEUE_FOR_ME:
            tasks_filter['annotations__was_cancelled'] = False

        already_done_tasks = Task.objects.filter(**tasks_filter)
        result = already_done_tasks.distinct().count()

        return result


class ProjectOnboardingSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectOnboarding
        fields = '__all__'


class ProjectLabelConfigSerializer(serializers.Serializer):
    label_config = serializers.CharField(help_text=Project.label_config.field.help_text)

    def validate_label_config(self, config):
        Project.validate_label_config(config)
        return config


class ProjectSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectSummary
        fields = '__all__'


class ProjectImportSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectImport
        fields = '__all__'


class ProjectReimportSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectReimport
        fields = '__all__'


class WorkSpaceSerializer(serializers.ModelSerializer):
    """工作区序列化器
    - 注意：原有的 member 字段已删除，工作区成员通过 WorkSpaceMember 维护
    - 暴露 assigned_projects_count 与 assignments 简要信息
    """

    assigned_projects_count = serializers.SerializerMethodField()
    assignments = serializers.SerializerMethodField()
    
    class Meta:
        model = WorkSpace
        fields = ['id', 'name', 'created_by', 'created_at', 'updated_at', 'organization', 'assigned_projects_count', 'assignments']
        read_only_fields = ['id', 'created_at', 'updated_at', 'organization', 'created_by', 'assigned_projects_count', 'assignments']
    
    def get_assigned_projects_count(self, obj):
        return obj.assignments.count()
    
    def get_assignments(self, obj):
        # 只在需要详细信息的上下文中返回分配详情
        if 'assignments' in self.context:
            return AssignmentSerializer(obj.assignments.select_related('project').all(), many=True, context=self.context).data
        return []


class AssignmentSerializer(serializers.ModelSerializer):
    project_title = serializers.CharField(source='project.title', read_only=True)
    workspace_name = serializers.CharField(source='workspace.name', read_only=True)
    
    class Meta:
        model = Assignment
        fields = ['id', 'project', 'workspace', 'project_title', 'workspace_name', 'assigned_by', 'assigned_at', 'status', 'updated_at']
        read_only_fields = ['id', 'assigned_at', 'updated_at', 'assigned_by']


class WorkSpaceMemberSerializer(serializers.ModelSerializer):
    """工作区成员序列化器，返回成员用户的简要信息"""

    member = UserSimpleSerializer(read_only=True)
    assigned_projects_count = serializers.SerializerMethodField()
    assigned_projects = serializers.SerializerMethodField()

    class Meta:
        model = WorkSpaceMember
        fields = ['id', 'workspace', 'member', 'role', 'joined_at', 'assigned_projects_count', 'assigned_projects']
        # id、joined_at 只读，workspace 和 member 由视图层设置
        read_only_fields = ['id', 'joined_at', 'assigned_projects_count', 'assigned_projects']
    
    def get_assigned_projects_count(self, obj):
        """获取该成员已分配的项目数量"""
        from projects.models import ProjectUserAssignment
        return ProjectUserAssignment.objects.filter(
            assigned_to=obj.member,
            assignment__workspace=obj.workspace
        ).count()
    
    def get_assigned_projects(self, obj):
        """获取该成员已分配的项目列表"""
        from projects.models import ProjectUserAssignment
        assignments = ProjectUserAssignment.objects.filter(
            assigned_to=obj.member,
            assignment__workspace=obj.workspace
        ).select_related('project', 'assignment')
        
        return [
            {
                'id': assignment.project.id,
                'title': assignment.project.title,
                'status': assignment.status,
                'assigned_at': assignment.assigned_at
            }
            for assignment in assignments
        ]


class ProjectBriefSerializer(serializers.ModelSerializer):
    """项目的简要信息，用于工作区项目列表展示"""

    task_number = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = ['id', 'title', 'created_at', 'task_number']

    def get_task_number(self, obj):
        # 返回项目下任务总数
        return obj.tasks.count()


class AssignmentWithProjectSerializer(serializers.ModelSerializer):
    """包含项目详情的分配序列化器，便于前端直接展示项目信息"""

    project = ProjectBriefSerializer(read_only=True)
    workspace_name = serializers.CharField(source='workspace.name', read_only=True)

    class Meta:
        model = Assignment
        fields = ['id', 'project', 'workspace', 'workspace_name', 'assigned_by', 'assigned_at', 'status', 'updated_at']
        read_only_fields = ['id', 'assigned_at', 'updated_at', 'assigned_by']


class ProjectModelVersionExtendedSerializer(serializers.Serializer):
    model_version = serializers.CharField()
    count = serializers.IntegerField()
    latest = serializers.DateTimeField()


class GetFieldsSerializer(serializers.Serializer):
    include = serializers.CharField(required=False)
    filter = serializers.CharField(required=False, default='all')

    def validate_include(self, value):
        if value is not None:
            value = value.split(',')
        return value

    def validate_filter(self, value):
        if value in ['all', 'pinned_only', 'exclude_pinned']:
            return value
