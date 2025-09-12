import React from 'react';
import { Button } from '../../../components';
import { Block, Elem } from '../../../utils/bem';

const TaskFilterBar = function({ filters, onStatusChange, onSearchChange }) {
                const statusOptions = [
                { value: 'all', label: '全部' },
                { value: 'pending', label: '待处理' },
                { value: 'in_progress', label: '进行中' },
                { value: 'completed', label: '已完成' }
              ];

  return (
    <Block name="task-filter-bar">
      <Elem name="header">
        <Elem name="title">筛选条件</Elem>
        <Elem name="status-filters">
          {statusOptions.map(function(option) {
            return (
              <Button
                key={option.value}
                size="small"
                look={filters.status === option.value ? 'primary' : 'default'}
                onClick={function() { onStatusChange(option.value); }}
              >
                {option.label}
              </Button>
            );
          })}
        </Elem>
      </Elem>
      
      <Elem name="search-section">
        <Elem name="search-label">搜索:</Elem>
        <Elem name="search-input">
          <input
            type="text"
            placeholder="搜索任务名称或描述..."
            value={filters.search}
            onChange={function(e) { onSearchChange(e.target.value); }}
          />
        </Elem>
      </Elem>
    </Block>
  );
};

export default TaskFilterBar;
