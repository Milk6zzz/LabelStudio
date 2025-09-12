import React from 'react';
import { Block, Elem } from '../../utils/bem';
import './NoAccess.scss';

export const NoAccess = ({ title = '无权访问', description = '您没有权限访问此页面' }) => {
  return (
    <Block name="no-access">
      <Elem name="content">
        <Elem name="title">{title}</Elem>
        <Elem name="description">{description}</Elem>
      </Elem>
    </Block>
  );
}; 