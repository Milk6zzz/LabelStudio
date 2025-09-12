#!/usr/bin/env python
# -*- coding: utf-8 -*-

import os
import sys
import subprocess
import platform

def run_command(command, cwd=None):
    """运行命令并返回执行结果"""
    try:
        print(f"执行命令: {command}")
        result = subprocess.run(command, shell=True, check=True, cwd=cwd)
        return True
    except subprocess.CalledProcessError as e:
        print(f"命令执行失败: {e}")
        return False

def main():
    print("启动Label Studio一键部署脚本")
    print("====================================")
    
    # 获取项目根目录
    project_root = os.path.dirname(os.path.abspath(__file__))
    print(f"项目根目录: {project_root}")
    
    # 1. 删除旧数据库文件
    print("1. 删除旧数据库文件...")
    # 默认Linux/Mac路径
    db_path = os.path.expanduser("~/.local/label-studio/label-studio/label_studio.sqlite3")
    
    # Windows路径 - 这里使用XY用户名作为示例，应该替换为实际的用户名
    if platform.system() == "Windows":
        # 使用USERPROFILE环境变量获取当前用户的主目录
        user_home = os.environ.get('USERPROFILE')
        db_path = os.path.join(user_home, "AppData", "Local", "label-studio", "label-studio", "label_studio.sqlite3")
        print(f"Windows数据库路径: {db_path}")
    
    if os.path.exists(db_path):
        try:
            os.remove(db_path)
            print("数据库文件已删除")
        except Exception as e:
            print(f"删除数据库文件失败: {e}")
            return False
    else:
        print("数据库文件不存在，跳过删除")
    
    # 2. 创建迁移文件
    print("2. 创建迁移文件...")
    if not run_command("poetry run python label_studio/manage.py migrate", cwd=project_root):
        print("数据库迁移失败！")
        return False
    print("数据库迁移成功")
    
    # 3. 编译前端文件
    print("3. 编译前端文件...")
    web_dir = os.path.join(project_root, "web")
    
    if not run_command("yarn install --frozen-lockfile", cwd=web_dir):
        print("前端依赖安装失败！")
        return False
    
    # 设置环境变量
    os.environ["NODE_ENV"] = "production"
    
    if not run_command("yarn ls:build", cwd=web_dir):
        print("前端构建失败！")
        return False
    
    # 4. 收集静态文件
    print("4. 收集静态文件...")
    if not run_command("poetry run python label_studio/manage.py collectstatic --noinput", cwd=project_root):
        print("静态文件收集失败！")
        return False
    print("静态文件收集成功")
    
    # 5. 启动服务器
    print("5. 启动服务器...")
    print("服务器启动中，请在浏览器中访问 http://localhost:8080")
    print("按 Ctrl+C 停止服务器")
    
    try:
        # 这将阻塞直到服务器停止
        subprocess.run("poetry run python label_studio/manage.py runserver", shell=True, check=True, cwd=project_root)
    except KeyboardInterrupt:
        print("\n服务器已停止")
    except subprocess.CalledProcessError as e:
        print(f"服务器启动失败: {e}")
        return False
    
    return True

if __name__ == "__main__":
    success = main()
    if not success:
        print("脚本执行失败！")
        sys.exit(1)
    else:
        print("脚本执行完成。") 