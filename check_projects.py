#!/usr/bin/env python
# -*- coding: utf-8 -*-

import os
import sys
import django

# 设置Django环境
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'label_studio.core.settings.label_studio')
django.setup()

from label_studio.projects.models import Project
from label_studio.tasks.models import Task

def check_data():
    print("=== 检查数据库中的项目 ===")
    projects = Project.objects.all()
    for project in projects:
        print(f"项目ID: {project.id}, 标题: {project.title}")
    
    print("\n=== 检查数据库中的任务 ===")
    tasks = Task.objects.all()
    for task in tasks:
        print(f"任务ID: {task.id}, 项目ID: {task.project_id}, 数据: {task.data}")
        if hasattr(task, 'project') and task.project:
            print(f"  项目对象: {task.project.title if hasattr(task.project, 'title') else 'No title'}")

if __name__ == "__main__":
    check_data()
