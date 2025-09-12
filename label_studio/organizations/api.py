"""This file and its contents are licensed under the Apache License 2.0. Please see the included NOTICE for copyright information and LICENSE for a copy of the license.
"""
import logging
import time
from django.db import transaction

from core.feature_flags import flag_set
from core.mixins import GetParentObjectMixin
from core.utils.common import load_func
from django.conf import settings
from django.urls import reverse
from django.utils.decorators import method_decorator
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from organizations.models import Organization, OrganizationMember
from organizations.serializers import (
    OrganizationIdSerializer,
    OrganizationInviteSerializer,
    OrganizationMemberUserSerializer,
    OrganizationSerializer,
    OrganizationsParamsSerializer,
)
from rest_framework import generics, status, serializers
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.generics import get_object_or_404
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from users.models import User

from label_studio.core.permissions import ViewClassPermission, all_permissions
from label_studio.core.utils.params import bool_from_request

logger = logging.getLogger(__name__)

HasObjectPermission = load_func(settings.MEMBER_PERM)

# 添加更新角色的序列化器
class UpdateMemberRoleSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=OrganizationMember.ROLE_CHOICES)

@method_decorator(
    name='get',
    decorator=swagger_auto_schema(
        tags=['Organizations'],
        x_fern_sdk_group_name='organizations',
        x_fern_sdk_method_name='list',
        operation_summary='List your organizations',
        operation_description="""
        Return a list of the organizations you've created or that you have access to.
        """,
    ),
)
class OrganizationListAPI(generics.ListCreateAPIView):
    queryset = Organization.objects.all()
    parser_classes = (JSONParser, FormParser, MultiPartParser)
    permission_required = ViewClassPermission(
        GET=all_permissions.organizations_view,
        PUT=all_permissions.organizations_change,
        POST=all_permissions.organizations_create,
        PATCH=all_permissions.organizations_change,
        DELETE=all_permissions.organizations_change,
    )
    serializer_class = OrganizationIdSerializer

    def filter_queryset(self, queryset):
        return queryset.filter(
            organizationmember__in=self.request.user.om_through.filter(deleted_at__isnull=True)
        ).distinct()

    def get(self, request, *args, **kwargs):
        return super(OrganizationListAPI, self).get(request, *args, **kwargs)

    @swagger_auto_schema(auto_schema=None)
    def post(self, request, *args, **kwargs):
        return super(OrganizationListAPI, self).post(request, *args, **kwargs)


class OrganizationMemberPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'

    def get_page_size(self, request):
        # emulate "unlimited" page_size
        if (
            self.page_size_query_param in request.query_params
            and request.query_params[self.page_size_query_param] == '-1'
        ):
            return 1000000
        return super().get_page_size(request)


@method_decorator(
    name='get',
    decorator=swagger_auto_schema(
        tags=['Organizations'],
        x_fern_sdk_group_name=['organizations', 'members'],
        x_fern_sdk_method_name='list',
        x_fern_pagination={
            'offset': '$request.page',
            'results': '$response.results',
        },
        operation_summary='Get organization members list',
        operation_description='Retrieve a list of the organization members and their IDs.',
    ),
)
class OrganizationMemberListAPI(generics.ListAPIView):
    parser_classes = (JSONParser, FormParser, MultiPartParser)
    permission_required = ViewClassPermission(
        GET=all_permissions.organizations_view,
        PUT=all_permissions.organizations_change,
        PATCH=all_permissions.organizations_change,
        DELETE=all_permissions.organizations_change,
    )
    serializer_class = OrganizationMemberUserSerializer
    pagination_class = OrganizationMemberPagination

    def get_serializer_context(self):
        return {
            'contributed_to_projects': bool_from_request(self.request.GET, 'contributed_to_projects', False),
            'request': self.request,
        }

    def get_queryset(self):
        org = generics.get_object_or_404(self.request.user.organizations, pk=self.kwargs[self.lookup_field])
        
        # 确保至少有一个Owner
        org.ensure_owner_exists()
        
        if flag_set('fix_backend_dev_3134_exclude_deactivated_users', self.request.user):
            serializer = OrganizationsParamsSerializer(data=self.request.GET)
            serializer.is_valid(raise_exception=True)
            active = serializer.validated_data.get('active')

            # return only active users (exclude DISABLED and NOT_ACTIVATED)
            if active:
                return org.active_members.order_by('user__username')

            # organization page to show all members
            return org.members.order_by('user__username')
        else:
            return org.members.order_by('user__username')


@method_decorator(
    name='delete',
    decorator=swagger_auto_schema(
        tags=['Organizations'],
        x_fern_sdk_group_name=['organizations', 'members'],
        x_fern_sdk_method_name='delete',
        operation_summary='Soft delete an organization member',
        operation_description='Soft delete a member from the organization.',
        manual_parameters=[
            openapi.Parameter(
                name='user_pk',
                type=openapi.TYPE_INTEGER,
                in_=openapi.IN_PATH,
                description='A unique integer value identifying the user to be deleted from the organization.',
            ),
        ],
        responses={
            204: 'Member deleted successfully.',
            405: 'User cannot soft delete self.',
            404: 'Member not found',
        },
    ),
)
class OrganizationMemberDetailAPI(GetParentObjectMixin, generics.RetrieveDestroyAPIView):
    permission_required = ViewClassPermission(
        DELETE=all_permissions.organizations_change,
    )
    parent_queryset = Organization.objects.all()
    parser_classes = (JSONParser, FormParser, MultiPartParser)
    permission_classes = (IsAuthenticated, HasObjectPermission)
    serializer_class = OrganizationMemberUserSerializer  # Assuming this is the right serializer
    http_method_names = ['delete', 'patch', 'get']  # 添加了patch用于更新角色

    def get(self, request, pk=None, user_pk=None):
        org = self.get_parent_object()
        if org != request.user.active_organization:
            raise PermissionDenied('You can only view members in your current active organization')

        user = get_object_or_404(User, pk=user_pk)
        member = get_object_or_404(OrganizationMember, user=user, organization=org, deleted_at__isnull=True)
        
        serializer = self.get_serializer(member)
        return Response(serializer.data)

    def delete(self, request, pk=None, user_pk=None):
        org = self.get_parent_object()
        if org != request.user.active_organization:
            raise PermissionDenied('You can delete members only for your current active organization')

        user = get_object_or_404(User, pk=user_pk)
        member = get_object_or_404(OrganizationMember, user=user, organization=org)
        if member.deleted_at is not None:
            raise NotFound('Member not found')

        if member.user_id == request.user.id:
            return Response({'detail': 'User cannot delete self'}, status=status.HTTP_405_METHOD_NOT_ALLOWED)
        
        # 获取当前用户的角色
        current_user_member = get_object_or_404(
            OrganizationMember, 
            user=request.user, 
            organization=org, 
            deleted_at__isnull=True
        )
        
        # 基于角色的删除权限校验
        if current_user_member.role == OrganizationMember.ROLE_OWNER:
            # Owner可以删除除自己外的任何用户
            if member.role == OrganizationMember.ROLE_OWNER and member.user_id != request.user.id:
                return Response({'detail': 'Cannot delete another Owner'}, status=status.HTTP_403_FORBIDDEN)
        else:
            # Admin和Annotator都没有删除权限
            return Response({'detail': 'Only Owner can delete users'}, status=status.HTTP_403_FORBIDDEN)

        # 执行硬删除
        try:
            with transaction.atomic():
                # 处理用户的任务锁
                if hasattr(user, 'task_locks') and user.task_locks.exists():
                    user.task_locks.all().delete()
                
                # 更新用户的活动组织
                if user.active_organization_id == org.id:
                    other_org = user.organizations.exclude(id=org.id).first()
                    user.active_organization = other_org
                    user.save(update_fields=['active_organization'])
                
                # 从数据库中删除成员关系
                member.delete()
                
                # 如果用户没有其他组织关联，修改邮箱以允许重新注册
                user_has_other_orgs = OrganizationMember.objects.filter(user=user).exists()
                if not user_has_other_orgs:
                    # 生成随机后缀，确保邮箱唯一性
                    random_suffix = f"_deleted_{int(time.time())}"
                    original_email = user.email
                    user.email = f"{original_email}{random_suffix}"
                    
                    # 如果用户有用户名，也修改用户名
                    if user.username:
                        user.username = f"{user.username}{random_suffix}"
                    else:
                        user.username = f"deleted{random_suffix}"
                    
                    # 禁用账户
                    user.is_active = False
                    user.save(update_fields=['email', 'username', 'is_active'])
                    
                    logger.info(f"User {original_email} has been marked as deleted and email changed to {user.email}")
        except Exception as e:
            logger.error(f"Error during user deletion: {str(e)}")
            return Response({'detail': f'Error deleting user: {str(e)}'}, 
                           status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            
        # 返回成功状态
        return Response(status=status.HTTP_204_NO_CONTENT)
    
    @swagger_auto_schema(
        tags=['Organizations'],
        x_fern_sdk_group_name=['organizations', 'members'],
        x_fern_sdk_method_name='update_role',
        operation_summary='Update member role',
        operation_description='Update the role of an organization member.',
        manual_parameters=[
            openapi.Parameter(
                name='user_pk',
                type=openapi.TYPE_INTEGER,
                in_=openapi.IN_PATH,
                description='A unique integer value identifying the user to update.',
            ),
        ],
        request_body=UpdateMemberRoleSerializer,
        responses={
            200: OrganizationMemberUserSerializer,
            403: 'Insufficient permissions to change role',
            404: 'Member not found',
        },
    )
    def patch(self, request, pk=None, user_pk=None):
        org = self.get_parent_object()
        if org != request.user.active_organization:
            raise PermissionDenied('You can update members only for your current active organization')

        user = get_object_or_404(User, pk=user_pk)
        member = get_object_or_404(OrganizationMember, user=user, organization=org, deleted_at__isnull=True)
        
        serializer = UpdateMemberRoleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_role = serializer.validated_data['role']
        
        # 防止角色降级为不支持的角色
        if new_role not in [role[0] for role in OrganizationMember.ROLE_CHOICES]:
            return Response({'detail': f'Invalid role: {new_role}'}, status=status.HTTP_400_BAD_REQUEST)
        
        # 获取当前用户的角色
        current_user_member = get_object_or_404(
            OrganizationMember, 
            user=request.user, 
            organization=org, 
            deleted_at__isnull=True
        )
        
        # 禁止修改自己的角色
        if member.user_id == request.user.id:
            return Response({'detail': 'Cannot change your own role'}, status=status.HTTP_403_FORBIDDEN)
        
        # 基于角色的权限校验
        if current_user_member.role == OrganizationMember.ROLE_OWNER:
            # Owner不能修改其他Owner
            if member.role == OrganizationMember.ROLE_OWNER:
                return Response({'detail': 'Cannot change role of another Owner'}, status=status.HTTP_403_FORBIDDEN)
        else:
            # 只有Owner可以修改用户角色
            return Response({'detail': 'Only Owner can change user roles'}, status=status.HTTP_403_FORBIDDEN)
        
        # 确保至少有一个Owner
        if member.role == OrganizationMember.ROLE_OWNER and new_role != OrganizationMember.ROLE_OWNER:
            owner_count = OrganizationMember.objects.filter(
                organization=org, 
                role=OrganizationMember.ROLE_OWNER,
                deleted_at__isnull=True
            ).count()
            
            if owner_count <= 1:
                return Response({'detail': 'Cannot change the role of the last Owner'}, status=status.HTTP_403_FORBIDDEN)
        
        # 记录角色变更
        logger.info(f"User role change: {request.user.email} changed {member.user.email}'s role from {member.role} to {new_role}")
        
        # 更新角色
        member.role = new_role
        member.save(update_fields=['role', 'updated_at'])
        
        response_serializer = self.get_serializer(member)
        return Response(response_serializer.data)


@method_decorator(
    name='get',
    decorator=swagger_auto_schema(
        tags=['Organizations'],
        x_fern_sdk_group_name='organizations',
        x_fern_sdk_method_name='get',
        operation_summary=' Get organization settings',
        operation_description='Retrieve the settings for a specific organization by ID.',
    ),
)
@method_decorator(
    name='patch',
    decorator=swagger_auto_schema(
        tags=['Organizations'],
        x_fern_sdk_group_name='organizations',
        x_fern_sdk_method_name='update',
        operation_summary='Update organization settings',
        operation_description='Update the settings for a specific organization by ID.',
    ),
)
class OrganizationAPI(generics.RetrieveUpdateAPIView):

    parser_classes = (JSONParser, FormParser, MultiPartParser)
    queryset = Organization.objects.all()
    permission_required = all_permissions.organizations_change
    serializer_class = OrganizationSerializer

    redirect_route = 'organizations-dashboard'
    redirect_kwarg = 'pk'

    def get(self, request, *args, **kwargs):
        return super(OrganizationAPI, self).get(request, *args, **kwargs)

    def patch(self, request, *args, **kwargs):
        return super(OrganizationAPI, self).patch(request, *args, **kwargs)

    @swagger_auto_schema(auto_schema=None)
    def put(self, request, *args, **kwargs):
        return super(OrganizationAPI, self).put(request, *args, **kwargs)


@method_decorator(
    name='get',
    decorator=swagger_auto_schema(
        tags=['Invites'],
        x_fern_sdk_group_name='organizations',
        x_fern_sdk_method_name='get_invite',
        operation_summary='Get organization invite link',
        operation_description='Get a link to use to invite a new member to an organization in Label Studio Enterprise.',
        responses={200: OrganizationInviteSerializer()},
    ),
)
class OrganizationInviteAPI(generics.RetrieveAPIView):
    parser_classes = (JSONParser,)
    queryset = Organization.objects.all()
    permission_required = all_permissions.organizations_change

    def get(self, request, *args, **kwargs):
        org = request.user.active_organization
        invite_url = '{}?token={}'.format(reverse('user-signup'), org.token)
        if hasattr(settings, 'FORCE_SCRIPT_NAME') and settings.FORCE_SCRIPT_NAME:
            invite_url = invite_url.replace(settings.FORCE_SCRIPT_NAME, '', 1)
        serializer = OrganizationInviteSerializer(data={'invite_url': invite_url, 'token': org.token})
        serializer.is_valid()
        return Response(serializer.data, status=200)


@method_decorator(
    name='post',
    decorator=swagger_auto_schema(
        tags=['Invites'],
        x_fern_sdk_group_name='organizations',
        x_fern_sdk_method_name='reset_token',
        operation_summary='Reset organization token',
        operation_description='Reset the token used in the invitation link to invite someone to an organization.',
        responses={200: OrganizationInviteSerializer()},
    ),
)
class OrganizationResetTokenAPI(APIView):
    permission_required = all_permissions.organizations_invite
    parser_classes = (JSONParser,)

    def post(self, request, *args, **kwargs):
        org = request.user.active_organization
        org.reset_token()
        logger.debug(f'New token for organization {org.pk} is {org.token}')
        invite_url = '{}?token={}'.format(reverse('user-signup'), org.token)
        serializer = OrganizationInviteSerializer(data={'invite_url': invite_url, 'token': org.token})
        serializer.is_valid()
        return Response(serializer.data, status=201)
