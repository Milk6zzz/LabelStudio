from django.db import migrations

def set_owner_roles(apps, schema_editor):
    """将组织创建者角色设置为Owner"""
    Organization = apps.get_model('organizations', 'Organization')
    OrganizationMember = apps.get_model('organizations', 'OrganizationMember')
    
    # 遍历所有组织
    for org in Organization.objects.all():
        if org.created_by:
            # 找到创建者的成员关系
            member = OrganizationMember.objects.filter(
                organization=org, 
                user=org.created_by,
                deleted_at__isnull=True
            ).first()
            
            if member:
                # 设置为Owner角色
                member.role = 'owner'
                member.save()
                
    # 确保每个组织至少有一个Owner
    for org in Organization.objects.all():
        owner_exists = OrganizationMember.objects.filter(
            organization=org,
            role='owner',
            deleted_at__isnull=True
        ).exists()
        
        if not owner_exists:
            # 如果没有Owner，将第一个成员提升为Owner
            first_member = OrganizationMember.objects.filter(
                organization=org,
                deleted_at__isnull=True
            ).order_by('created_at').first()
            
            if first_member:
                first_member.role = 'owner'
                first_member.save()


class Migration(migrations.Migration):

    dependencies = [
        ('organizations', '0007_organizationmember_role'),
    ]

    operations = [
        migrations.RunPython(set_owner_roles, migrations.RunPython.noop),
    ] 