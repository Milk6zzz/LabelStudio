# 标注员任务API文档

## 概述

本文档描述了为标注员任务列表页面实现的后端API功能。该API允许标注员查看分配给自己的任务，支持状态筛选和搜索功能。

## API端点

### 获取标注员任务列表

**URL:** `/api/tasks/annotator/`  
**方法:** `GET`  
**权限:** 需要 `tasks_view` 权限

#### 请求参数

| 参数名 | 类型 | 必填 | 默认值 | 说明 |
|--------|------|------|--------|------|
| status | string | 否 | all | 任务状态筛选：all(全部), pending(待处理), in_progress(进行中), completed(已完成) |
| search | string | 否 | - | 搜索关键词，用于在任务标题、描述和项目名称中搜索 |
| page | integer | 否 | 1 | 页码 |
| page_size | integer | 否 | 20 | 每页任务数量 |

#### 响应格式

```json
{
  "tasks": [
    {
      "id": 1,
      "title": "任务标题",
      "description": "任务描述",
      "project_name": "项目名称",
      "project_id": 1,
      "status": "pending",
      "created_at": "2023-01-01T00:00:00Z",
      "updated_at": "2023-01-01T00:00:00Z",
      "is_labeled": false
    }
  ],
  "total": 10,
  "page": 1,
  "page_size": 20
}
```

#### 状态说明

- `pending`: 待处理 - 任务尚未开始标注
- `in_progress`: 进行中 - 任务已开始标注但未完成
- `completed`: 已完成 - 任务标注已完成

## 实现细节

### 数据库表关系

API使用以下数据库表来获取标注员的任务：

1. **ProjectUserAssignment**: 项目用户分配表，记录哪些项目分配给了哪些用户
2. **Task**: 任务表，包含具体的标注任务
3. **Project**: 项目表，包含项目信息

### 权限控制

- 只返回分配给当前用户的项目中的任务
- 只返回用户所属组织下的项目任务
- 需要 `tasks_view` 权限

### 数据筛选

- **状态筛选**: 根据任务的 `is_labeled` 字段和标注记录判断任务状态
- **搜索功能**: 在任务数据和项目标题中搜索关键词
- **分页**: 支持分页查询，提高性能

## 前端集成

前端 `useTaskData.js` hook 已更新为调用新的API端点：

```javascript
const response = await api.callApi('tasks/annotator', { 
  params,
  signal: abortController.signal 
});
```

## 文件修改

### 后端文件

1. **label_studio/tasks/serializers.py**
   - 添加 `AnnotatorTaskSerializer` 序列化器

2. **label_studio/tasks/api.py**
   - 添加 `AnnotatorTaskListAPI` API视图
   - 导入新的序列化器

3. **label_studio/tasks/urls.py**
   - 添加新的URL路由：`path('annotator/', api.AnnotatorTaskListAPI.as_view(), name='annotator-task-list')`

### 前端文件

1. **web/apps/labelstudio/src/pages/AnnotatorTaskList/hooks/useTaskData.js**
   - 更新API调用端点从 `tasks` 改为 `tasks/annotator`

## 使用示例

### 获取所有任务

```bash
GET /api/tasks/annotator/
```

### 获取待处理任务

```bash
GET /api/tasks/annotator/?status=pending
```

### 搜索任务

```bash
GET /api/tasks/annotator/?search=测试
```

### 分页查询

```bash
GET /api/tasks/annotator/?page=2&page_size=10
```

## 注意事项

1. 确保用户已通过 `ProjectUserAssignment` 表分配了项目
2. 任务状态基于 `is_labeled` 字段和标注记录自动计算
3. 搜索功能支持在任务数据和项目标题中查找
4. API返回的数据格式与前端期望的格式完全匹配

