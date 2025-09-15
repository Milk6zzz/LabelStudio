import React from 'react';
import { Block, Elem } from '../../../utils/bem';

const StatusTag = ({ status }) => {
  // 安全检查：确保status参数存在且为字符串
  let validStatus = status;
  if (!validStatus || typeof validStatus !== 'string') {
    console.warn('StatusTag: invalid status prop:', status);
    validStatus = 'pending';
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
      case 'completed':
        return { 
          color: '#4caf50', 
          label: '已完成', 
          bgColor: '#e8f5e8',
          className: 'completed'
        };
      default:
        return { 
          color: '#ff9500', 
          label: '待处理', 
          bgColor: '#fff3e0',
          className: 'pending'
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
