import React from 'react';
import { Block, Elem } from '../../utils/bem';
import { Spinner } from '../../components';
import { Button } from '../../components/Button/Button';
import TaskFilterBar from './components/TaskFilterBar';
import TaskTable from './components/TaskTable';
import { useTaskData } from './hooks/useTaskData';
import './AnnotatorTaskList.scss';

export const AnnotatorTaskList = function() {
  // 调试日志
  console.log('AnnotatorTaskList component loaded!');

  const {
    tasks,
    loading,
    error,
    filters,
    updateFilters,
    handleTaskClick,
    refreshTasks
  } = useTaskData();

  if (loading) {
    return (
      <Block name="annotator-task-list" mod={{ loading: true }}>
        <Elem name="loading-container">
          <Spinner size={64} />
          <Elem name="loading-text">加载任务数据中...</Elem>
        </Elem>
      </Block>
    );
  }

  if (error) {
    return (
      <Block name="annotator-task-list" mod={{ error: true }}>
        <Elem name="error-container">
          <Elem name="error-icon">⚠️</Elem>
          <Elem name="error-title">加载失败</Elem>
          <Elem name="error-message">{error}</Elem>
          <Button
            look="primary"
            onClick={refreshTasks}
          >
            重新加载
          </Button>
        </Elem>
      </Block>
    );
  }

  return (
    <Block name="annotator-task-list">
      <Elem name="header">
        <Elem name="title">我的标注任务</Elem>
        <Elem name="subtitle">管理您的所有标注任务，查看进度和状态</Elem>
      </Elem>

      <TaskFilterBar
        filters={filters}
        onStatusChange={function(status) { updateFilters({ status }); }}
        onSearchChange={function(search) { updateFilters({ search }); }}
      />

      <Elem name="toolbar">
        <Elem name="task-count">
          共找到 {tasks.length} 个任务
        </Elem>
        <Elem name="actions">
          {/*<Button*/}
          {/*  look="primary"*/}
          {/*  onClick={function() { alert('新建任务功能待实现'); }}*/}
          {/*>*/}
          {/*  新建任务*/}
          {/*</Button>*/}
          {/*<Button*/}
          {/*  look="secondary"*/}
          {/*  onClick={function() { alert('批量操作功能待实现'); }}*/}
          {/*>*/}
          {/*  批量操作*/}
          {/*</Button>*/}
        </Elem>
      </Elem>

      <TaskTable tasks={tasks} onTaskClick={handleTaskClick} />
    </Block>
  );
};

// 页面路由配置
AnnotatorTaskList.title = "我的标注任务";
AnnotatorTaskList.path = "/tasks";
AnnotatorTaskList.exact = true;
AnnotatorTaskList.key = "annotator-task-list";
AnnotatorTaskList.routes = function() { return []; };
AnnotatorTaskList.context = function() { return null; };
AnnotatorTaskList.modal = false;
