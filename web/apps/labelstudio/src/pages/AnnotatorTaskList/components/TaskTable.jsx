import React from 'react';
import { Button } from '../../../components';
import { Block, Elem } from '../../../utils/bem';
import StatusTag from './StatusTag';

const TaskTable = function({ tasks, onTaskClick }) {
  // 安全检查：确保tasks是数组
  if (!Array.isArray(tasks)) {
    console.error('TaskTable: tasks is not an array:', tasks);
    return (
      <Block name="task-table" mod={{ error: true }}>
        <Elem name="error-state">
          <Elem name="icon">⚠️</Elem>
          <Elem name="title">数据格式错误</Elem>
          <Elem name="description">任务数据格式不正确</Elem>
        </Elem>
      </Block>
    );
  }

  if (tasks.length === 0) {
    return (
      <Block name="task-table" mod={{ empty: true }}>
        <Elem name="empty-state">
          <Elem name="icon">📋</Elem>
          <Elem name="title">暂无任务数据</Elem>
          <Elem name="description">当前没有可用的标注任务</Elem>
        </Elem>
      </Block>
    );
  }

  return (
    <Block name="task-table">
      <Elem name="table-container">
        <table>
          <thead>
            <tr>
              <th>任务ID</th>
              <th>任务名称</th>
              <th>项目</th>
              <th>状态</th>
              <th>创建时间</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {tasks.map(function(task) {
              // 安全检查：确保task对象存在且有必要属性
              if (!task || typeof task !== 'object') {
                console.error('TaskTable: invalid task object:', task);
                return null;
              }

              const taskId = task.id || task.pk || 'N/A';
              const taskTitle = task.title || task.name || '未命名任务';
              const projectName = task.project_name || (task.project && task.project.title) || '未知项目';
              const taskStatus = task.status || 'unknown';
              const createdAt = task.created_at || task.created || '';

              return (
                <tr 
                  key={taskId}
                  onClick={function() { onTaskClick(task); }}
                  style={{ cursor: 'pointer' }}
                >
                  <td>#{taskId}</td>
                  <td>
                    <Elem name="task-title">{taskTitle}</Elem>
                  </td>
                  <td>{projectName}</td>
                  <td>
                    <StatusTag status={taskStatus} />
                  </td>
                  <td>
                    {createdAt ? new Date(createdAt).toLocaleDateString() : '未知时间'}
                  </td>
                  <td>
                    <Button
                      size="small"
                      look="primary"
                      onClick={function(e) {
                        e.stopPropagation();
                        onTaskClick(task);
                      }}
                    >
                      开始标注
                    </Button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </Elem>
    </Block>
  );
};

export default TaskTable;
