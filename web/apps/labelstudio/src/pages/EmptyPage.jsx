import React from 'react';
import { Button } from '../components';
import { Block, Elem } from '../utils/bem';

export const EmptyPage = ({ title = "无权访问", description = "您没有权限访问此页面", redirectTo = "/projects" }) => {
  return (
    <Block name="empty-page" style={{ 
      display: 'flex', 
      flexDirection: 'column', 
      alignItems: 'center', 
      justifyContent: 'center',
      height: '100%',
      padding: '40px'
    }}>
      <Elem name="icon" tag="img" src="/static/images/no_access.svg" style={{ width: '200px', marginBottom: '20px' }} />
      <Elem name="title" tag="h1" style={{ fontSize: '24px', marginBottom: '16px' }}>
        {title}
      </Elem>
      <Elem name="description" style={{ marginBottom: '24px', textAlign: 'center', color: '#666' }}>
        {description}
      </Elem>
      <Button to={redirectTo} look="primary">
        返回项目列表
      </Button>
    </Block>
  );
}; 