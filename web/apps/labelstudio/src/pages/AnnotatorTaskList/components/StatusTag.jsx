import React from 'react';
import { Block, Elem } from '../../../utils/bem';

const StatusTag = ({ status }) => {
  // 安全检查：确保status参数存在且为字符串
  let validStatus = status;
  if (!validStatus || typeof validStatus !== 'string') {
    console.warn('StatusTag: invalid status prop:', status);
    validStatus = 'unknown';
  }

  const getStatusConfig = (statusValue) => {
    switch (statusValue) {
      case 'pending':
        return { 
          color: '#ff9500', 
          label: '待处理', 
          bgColor: '#fff3e0',
          className: 'pending'
        };
      case 'in_progress':
        return { 
          color: '#2196f3', 
          label: '进行中', 
          bgColor: '#e3f2fd',
          className: 'in-progress'
        };
      case 'completed':
        return { 
          color: '#4caf50', 
          label: '已完成', 
          bgColor: '#e8f5e8',
          className: 'completed'
        };
      case 'skipped':
        return { 
          color: '#9e9e9e', 
          label: '已跳过', 
          bgColor: '#f5f5f5',
          className: 'skipped'
        };
      case 'unknown':
      default:
        return { 
          color: '#666', 
          label: '未知', 
          bgColor: '#f0f0f0',
          className: 'unknown'
        };
    }
  };

  const config = getStatusConfig(validStatus);

  return (
    <Block name="status-tag" mod={{ status: config.className }}>
      <Elem 
        name="label"
        style={{
          display: 'inline-block',
          padding: '4px 8px',
          borderRadius: '12px',
          fontSize: '12px',
          fontWeight: '500',
          color: config.color,
          backgroundColor: config.bgColor,
          border: `1px solid ${config.color}`,
          textAlign: 'center',
          minWidth: '60px'
        }}
      >
        {config.label}
      </Elem>
    </Block>
  );
};

export default StatusTag;
