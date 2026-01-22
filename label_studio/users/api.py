"""This file and its contents are licensed under the Apache License 2.0. Please see the included NOTICE for copyright information and LICENSE for a copy of the license.
"""
import logging
import random

import drf_yasg.openapi as openapi
from core.permissions import ViewClassPermission, all_permissions
from django.core.cache import cache
from django.utils.decorators import method_decorator
from drf_yasg.utils import no_body, swagger_auto_schema
from rest_framework import generics, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework import status
from rest_framework.views import APIView
from users.email_utils import send_email_smtp
from users.forms import UserSignupForm, LoginForm, validate_password_strength, PASS_VALIDATION_ERR
from users.functions import check_avatar, proceed_registration, login as user_login
from users.models import User
from users.serializers import UserSerializer, UserSerializerUpdate
from django.contrib.auth import authenticate, login
from organizations.models import Organization
from django import forms

logger = logging.getLogger(__name__)

_user_schema = openapi.Schema(
    type=openapi.TYPE_OBJECT,
    properties={
        'id': openapi.Schema(type=openapi.TYPE_INTEGER, description='User ID'),
        'first_name': openapi.Schema(type=openapi.TYPE_STRING, description='First name of the user'),
        'last_name': openapi.Schema(type=openapi.TYPE_STRING, description='Last name of the user'),
        'username': openapi.Schema(type=openapi.TYPE_STRING, description='Username of the user'),
        'email': openapi.Schema(type=openapi.TYPE_STRING, description='Email of the user'),
        'avatar': openapi.Schema(type=openapi.TYPE_STRING, description='Avatar URL of the user'),
        'initials': openapi.Schema(type=openapi.TYPE_STRING, description='Initials of the user'),
        'phone': openapi.Schema(type=openapi.TYPE_STRING, description='Phone number of the user'),
        'allow_newsletters': openapi.Schema(
            type=openapi.TYPE_BOOLEAN, description='Whether the user allows newsletters'
        ),
    },
)


@method_decorator(
    name='update',
    decorator=swagger_auto_schema(
        tags=['Users'],
        x_fern_audiences=['internal'],
        operation_summary='Save user details',
        operation_description="""
    Save details for a specific user, such as their name or contact information, in Label Studio.
    """,
        manual_parameters=[
            openapi.Parameter(name='id', type=openapi.TYPE_INTEGER, in_=openapi.IN_PATH, description='User ID'),
        ],
        request_body=UserSerializer,
    ),
)
@method_decorator(
    name='list',
    decorator=swagger_auto_schema(
        tags=['Users'],
        x_fern_sdk_group_name='users',
        x_fern_sdk_method_name='list',
        x_fern_audiences=['public'],
        operation_summary='List users',
        operation_description='List the users that exist on the Label Studio server.',
    ),
)
@method_decorator(
    name='create',
    decorator=swagger_auto_schema(
        tags=['Users'],
        x_fern_sdk_group_name='users',
        x_fern_sdk_method_name='create',
        x_fern_audiences=['public'],
        operation_summary='Create new user',
        operation_description='Create a user in Label Studio.',
        request_body=_user_schema,
        responses={201: UserSerializer},
    ),
)
@method_decorator(
    name='retrieve',
    decorator=swagger_auto_schema(
        tags=['Users'],
        x_fern_sdk_group_name='users',
        x_fern_sdk_method_name='get',
        x_fern_audiences=['public'],
        operation_summary='Get user info',
        operation_description='Get info about a specific Label Studio user, based on the user ID.',
        manual_parameters=[
            openapi.Parameter(name='id', type=openapi.TYPE_INTEGER, in_=openapi.IN_PATH, description='User ID'),
        ],
        request_body=no_body,
        responses={200: UserSerializer},
    ),
)
@method_decorator(
    name='partial_update',
    decorator=swagger_auto_schema(
        tags=['Users'],
        x_fern_sdk_group_name='users',
        x_fern_sdk_method_name='update',
        x_fern_audiences=['public'],
        operation_summary='Update user details',
        operation_description="""
        Update details for a specific user, such as their name or contact information, in Label Studio.
        """,
        manual_parameters=[
            openapi.Parameter(name='id', type=openapi.TYPE_INTEGER, in_=openapi.IN_PATH, description='User ID'),
        ],
        request_body=_user_schema,
        responses={200: UserSerializer},
    ),
)
@method_decorator(
    name='destroy',
    decorator=swagger_auto_schema(
        tags=['Users'],
        x_fern_sdk_group_name='users',
        x_fern_sdk_method_name='delete',
        x_fern_audiences=['public'],
        operation_summary='Delete user',
        operation_description='Delete a specific Label Studio user.',
        manual_parameters=[
            openapi.Parameter(name='id', type=openapi.TYPE_INTEGER, in_=openapi.IN_PATH, description='User ID'),
        ],
        request_body=no_body,
    ),
)
class UserAPI(viewsets.ModelViewSet):
    serializer_class = UserSerializer
    permission_required = ViewClassPermission(
        GET=all_permissions.organizations_change,
        PUT=all_permissions.organizations_change,
        POST=all_permissions.organizations_change,
        PATCH=all_permissions.organizations_view,
        DELETE=all_permissions.organizations_change,
    )
    http_method_names = ['get', 'post', 'head', 'patch', 'delete']

    def get_queryset(self):
        return User.objects.filter(organizations=self.request.user.active_organization)

    @swagger_auto_schema(auto_schema=None, methods=['delete', 'post'])
    @action(detail=True, methods=['delete', 'post'], permission_required=all_permissions.avatar_any)
    def avatar(self, request, pk):
        if request.method == 'POST':
            avatar = check_avatar(request.FILES)
            request.user.avatar = avatar
            request.user.save()
            return Response({'detail': 'avatar saved'}, status=200)

        elif request.method == 'DELETE':
            request.user.avatar = None
            request.user.save()
            return Response(status=204)

    def get_serializer_class(self):
        if self.request.method in {'PUT', 'PATCH'}:
            return UserSerializerUpdate
        return super().get_serializer_class()

    def get_serializer_context(self):
        context = super(UserAPI, self).get_serializer_context()
        context['user'] = self.request.user
        return context

    def update(self, request, *args, **kwargs):
        return super(UserAPI, self).update(request, *args, **kwargs)

    def list(self, request, *args, **kwargs):
        return super(UserAPI, self).list(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        return super(UserAPI, self).create(request, *args, **kwargs)

    def perform_create(self, serializer):
        instance = serializer.save()
        self.request.user.active_organization.add_user(instance)

    def retrieve(self, request, *args, **kwargs):
        return super(UserAPI, self).retrieve(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        result = super(UserAPI, self).partial_update(request, *args, **kwargs)

        # throw MethodNotAllowed if read-only fields are attempted to be updated
        read_only_fields = self.get_serializer_class().Meta.read_only_fields
        for field in read_only_fields:
            if field in request.data:
                raise MethodNotAllowed('PATCH', detail=f'Cannot update read-only field: {field}')

        # newsletters
        if 'allow_newsletters' in request.data:
            user = User.objects.get(id=request.user.id)  # we need an updated user
            request.user.advanced_json = {  # request.user instance will be unchanged in request all the time
                'email': user.email,
                'allow_newsletters': user.allow_newsletters,
                'update-notifications': 1,
                'new-user': 0,
            }
        return result

    def destroy(self, request, *args, **kwargs):
        return super(UserAPI, self).destroy(request, *args, **kwargs)


@method_decorator(
    name='post',
    decorator=swagger_auto_schema(
        tags=['Users'],
        x_fern_sdk_group_name='users',
        x_fern_sdk_method_name='reset_token',
        x_fern_audiences=['public'],
        operation_summary='Reset user token',
        operation_description='Reset the user token for the current user.',
        request_body=no_body,
        responses={
            201: openapi.Response(
                description='User token response',
                schema=openapi.Schema(
                    description='User token',
                    type=openapi.TYPE_OBJECT,
                    properties={'token': openapi.Schema(description='Token', type=openapi.TYPE_STRING)},
                ),
            )
        },
    ),
)
class UserResetTokenAPI(APIView):
    parser_classes = (JSONParser, FormParser, MultiPartParser)
    queryset = User.objects.all()
    permission_classes = (IsAuthenticated,)

    def post(self, request, *args, **kwargs):
        user = request.user
        token = user.reset_token()
        logger.debug(f'New token for user {user.pk} is {token.key}')
        return Response({'token': token.key}, status=201)


@method_decorator(
    name='get',
    decorator=swagger_auto_schema(
        tags=['Users'],
        x_fern_sdk_group_name='users',
        x_fern_sdk_method_name='get_token',
        x_fern_audiences=['public'],
        operation_summary='Get user token',
        operation_description='Get a user token to authenticate to the API as the current user.',
        request_body=no_body,
        responses={
            200: openapi.Response(
                description='User token response',
                schema=openapi.Schema(
                    description='User token',
                    type=openapi.TYPE_OBJECT,
                    properties={'detail': openapi.Schema(description='Token', type=openapi.TYPE_STRING)},
                ),
            )
        },
    ),
)
class UserGetTokenAPI(APIView):
    parser_classes = (JSONParser,)
    permission_classes = (IsAuthenticated,)

    def get(self, request, *args, **kwargs):
        user = request.user
        token = Token.objects.get(user=user)
        return Response({'token': str(token)}, status=200)


@method_decorator(
    name='get',
    decorator=swagger_auto_schema(
        tags=['Users'],
        x_fern_sdk_group_name='users',
        x_fern_sdk_method_name='whoami',
        x_fern_audiences=['public'],
        operation_summary='Retrieve my user',
        operation_description='Retrieve details of the account that you are using to access the API.',
        request_body=no_body,
        responses={200: UserSerializer},
    ),
)
class UserWhoAmIAPI(generics.RetrieveAPIView):
    parser_classes = (JSONParser, FormParser, MultiPartParser)
    queryset = User.objects.all()
    permission_classes = (IsAuthenticated,)
    serializer_class = UserSerializer

    def get_object(self):
        return self.request.user

    def get(self, request, *args, **kwargs):
        return super(UserWhoAmIAPI, self).get(request, *args, **kwargs)


@method_decorator(
    name='post',
    decorator=swagger_auto_schema(
        tags=['Users'],
        operation_summary='Send email verification code',
        operation_description='Send a 6-digit verification code to the specified email address.',
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=['email'],
            properties={
                'email': openapi.Schema(type=openapi.TYPE_STRING, description='Email address to send verification code to'),
            },
        ),
        responses={
            200: openapi.Response(
                description='Success',
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={'detail': openapi.Schema(type=openapi.TYPE_STRING)},
                ),
            ),
            400: openapi.Response(description='Bad request'),
        },
    ),
)
class SendEmailCodeAPI(APIView):
    """API endpoint to send email verification code"""
    parser_classes = (JSONParser, FormParser)
    permission_classes = (AllowAny,)

    def post(self, request, *args, **kwargs):
        email = request.data.get('email', '').strip().lower()

        if not email:
            raise ValidationError({'email': '请输入邮箱地址'})

        # Validate email format
        from django.core.validators import validate_email
        from django.core.exceptions import ValidationError as DjangoValidationError
        try:
            validate_email(email)
        except DjangoValidationError:
            raise ValidationError({'email': '邮箱格式不正确，请输入有效邮箱'})

        # Check if user already exists
        if User.objects.filter(email=email).exists():
            raise ValidationError({'email': '该邮箱已注册，请更换邮箱'})

        # Generate 6-digit verification code
        code = ''.join([str(random.randint(0, 9)) for _ in range(6)])

        # Save code to cache (5 minutes = 300 seconds)
        cache_key = f'email_verification_code_{email}'
        cache.set(cache_key, code, 300)

        # Send email
        if send_email_smtp(email, code):
            logger.info(f'Verification code sent to {email}')
            return Response({'detail': '验证码已发送'}, status=200)

        logger.error(f'Failed to send verification code to {email}')
        # Raise simple ValidationError message as requested
        return Response(
            {'detail': '验证码发送失败，请稍后重试'},
            status=400
        )

@method_decorator(
    name='post',
    decorator=swagger_auto_schema(
        tags=['Users'],
        operation_summary='Verify email code and register user',
        operation_description='Verify the email verification code and create a new user account.',
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=['email', 'code', 'password'],
            properties={
                'email': openapi.Schema(type=openapi.TYPE_STRING, description='Email address'),
                'code': openapi.Schema(type=openapi.TYPE_STRING, description='6-digit verification code'),
                'password': openapi.Schema(type=openapi.TYPE_STRING, description='User password'),
            },
        ),
        responses={
            200: openapi.Response(
                description='Success',
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={'detail': openapi.Schema(type=openapi.TYPE_STRING)},
                ),
            ),
            400: openapi.Response(description='Bad request'),
        },
    ),
)
class VerifyEmailCodeAPI(APIView):
    """API endpoint to verify email code and register user"""
    parser_classes = (JSONParser, FormParser)
    permission_classes = (AllowAny,)

    def post(self, request, *args, **kwargs):
        email = request.data.get('email', '').strip().lower()
        code = request.data.get('code', '').strip()
        password = request.data.get('password', '')

        # 逐个字段验证，提供清晰的错误提示
        errors = {}

        # 验证邮箱
        if not email:
            errors['email'] = ['请输入邮箱地址']
        else:
            # Validate email format
            from django.core.validators import validate_email
            from django.core.exceptions import ValidationError as DjangoValidationError
            try:
                validate_email(email)
            except DjangoValidationError:
                errors['email'] = ['邮箱格式不正确，请输入有效邮箱']
            else:
                # Check if user already exists
                if User.objects.filter(email=email).exists():
                    errors['email'] = ['该邮箱已被注册，请使用其他邮箱']

        # 验证验证码
        if not code:
            errors['code'] = ['请输入验证码']
        else:
            cache_key = f'email_verification_code_{email}'
            cached_code = cache.get(cache_key)

            if not cached_code:
                errors['code'] = ['验证码已过期，请重新获取']
            elif cached_code != code:
                errors['code'] = ['验证码错误']

        # 验证密码（先检查是否为空，再检查强度）
        if not password:
            errors['password'] = ['请输入密码']
        else:
            # 使用表单的密码验证逻辑
            from users.forms import validate_password_strength
            try:
                validate_password_strength(password)
            except forms.ValidationError as e:
                # 获取密码验证的错误信息（Django ValidationError 的错误消息在 messages 中）
                error_msg = e.messages[0] if e.messages else str(e)
                errors['password'] = [error_msg]

        # 如果有任何验证错误，直接返回
        if errors:
            raise ValidationError(errors)

        # 所有验证通过，创建用户
        user_form = UserSignupForm({
            'email': email,
            'password': password,
        })

        # 双重验证（虽然前面已经验证过，但这里确保表单验证通过）
        if not user_form.is_valid():
            # 如果表单验证失败，合并错误信息
            form_errors = {}
            for field, field_errors in user_form.errors.items():
                form_errors[field] = list(field_errors)
            raise ValidationError(form_errors)

        # Save user using existing registration logic
        try:
            # Create user
            user = user_form.save()
            user.username = user.email.split('@')[0]
            user.save()

            # Add user to organization
            from organizations.models import Organization
            if Organization.objects.exists():
                org = Organization.objects.first()
                org.add_user(user)
            else:
                org = Organization.create_organization(created_by=user, title='Label Studio')
            user.active_organization = org
            user.save(update_fields=['active_organization'])

            # Auto login user
            from users.functions import login as user_login
            user_login(request, user, backend='django.contrib.auth.backends.ModelBackend')

            # Delete verification code from cache after successful registration
            cache.delete(cache_key)

            # Return success response
            return Response({'detail': '注册成功'}, status=200)
        except Exception as e:
            logger.error(f'Failed to register user {email}: {str(e)}')
            raise ValidationError({'detail': f'注册失败: {str(e)}'})


@method_decorator(
    name='post',
    decorator=swagger_auto_schema(
        tags=['Users'],
        operation_summary='Login with email and password',
        operation_description='Authenticate user with email and password, create session',
        request_body=openapi.Schema(
            type=openapi.TYPE_OBJECT,
            required=['email', 'password'],
            properties={
                'email': openapi.Schema(type=openapi.TYPE_STRING, description='User email address'),
                'password': openapi.Schema(type=openapi.TYPE_STRING, description='User password'),
            },
        ),
        responses={
            200: openapi.Response(
                description='Login successful',
                schema=openapi.Schema(
                    type=openapi.TYPE_OBJECT,
                    properties={
                        'detail': openapi.Schema(type=openapi.TYPE_STRING),
                        'user': _user_schema,
                    },
                ),
            ),
            400: openapi.Response(description='Invalid credentials'),
        },
    ),
)
class UserLoginAPI(APIView):
    """API endpoint for user login with email and password"""
    parser_classes = (JSONParser, FormParser)
    permission_classes = (AllowAny,)

    def post(self, request, *args, **kwargs):
        email = request.data.get('email', '').strip().lower()
        password = request.data.get('password', '')

        if not email or not password:
            raise ValidationError({'detail': '请输入邮箱和密码'})

        # Validate email format
        from django.core.validators import validate_email
        from django.core.exceptions import ValidationError as DjangoValidationError
        try:
            validate_email(email)
        except DjangoValidationError:
            raise ValidationError({'detail': '邮箱格式不正确'})

        # Validate password format
        try:
            validate_password_strength(password)
        except forms.ValidationError as e:
            raise ValidationError({'password': [PASS_VALIDATION_ERR]})

        # Authenticate user
        user = authenticate(request, email=email, password=password)

        if user is None:
            # Check if user exists
            if not User.objects.filter(email=email).exists():
                raise ValidationError({'detail': '该邮箱尚未注册'})
            else:
                raise ValidationError({'detail': '密码错误'})

        if not user.is_active:
            raise ValidationError({'detail': '账号已被禁用，请联系管理员'})

        # Login user (create session)
        login(request, user, backend='django.contrib.auth.backends.ModelBackend')

        # Set user's active organization
        try:
            org = Organization.find_by_user(user)
            if org:
                user.active_organization = org
                user.save(update_fields=['active_organization'])
        except Exception as e:
            logger.warning(f'Failed to set active organization for user {email}: {str(e)}')

        # Serialize user data
        serializer = UserSerializer(user)

        logger.info(f'User {email} logged in successfully')

        return Response({
            'detail': '登录成功',
            'user': serializer.data
        }, status=200)
