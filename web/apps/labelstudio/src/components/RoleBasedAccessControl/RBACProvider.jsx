import React, { createContext, useContext, useEffect, useState } from 'react';
import { Redirect } from 'react-router-dom';
import { useAPI } from '../../providers/ApiProvider';
import { Spinner } from '../Spinner/Spinner';
import { Block } from '../../utils/bem';

// 创建RBAC上下文
export const RBACContext = createContext({
  currentUserRole: null,
  isOwner: false,
  isAdmin: false,
  isAnnotator: false,
  isLoading: true,
  error: null,
});

// RBAC Provider组件
export const RBACProvider = ({ children }) => {
  const api = useAPI();
  const [currentUserRole, setCurrentUserRole] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);

  // 获取当前用户角色
  useEffect(() => {
    const fetchUserRole = async () => {
      try {
        setIsLoading(true);
        // 先获取当前用户信息
        const whoami = await api.callApi('me');
        if (!whoami) {
          throw new Error('无法获取当前用户信息');
        }

        // 获取当前用户所在组织的成员信息
        const response = await api.callApi('memberships', {
          params: {
            pk: 1,
            page: 1,
            page_size: 30,
          },
        });

        if (response && response.results) {
          const currentUserMembership = response.results.find(
            membership => membership.user.id === whoami.id
          );
          
          if (currentUserMembership) {
            setCurrentUserRole(currentUserMembership.role);
          } else {
            console.warn('未找到当前用户的成员信息');
            setCurrentUserRole('annotator'); // 默认设置为最低权限
          }
        }
      } catch (err) {
        console.error("Failed to fetch user role:", err);
        // 确保错误对象是标准格式
        setError({
          message: typeof err === 'string' 
            ? err 
            : (err && err.message) || '加载权限时出现未知错误'
        });
      } finally {
        setIsLoading(false);
      }
    };

    fetchUserRole();
  }, []);

  // RBAC上下文值
  const contextValue = {
    currentUserRole,
    isOwner: currentUserRole === 'owner',
    isAdmin: currentUserRole === 'admin',
    isAnnotator: currentUserRole === 'annotator',
    isLoading,
    error,
  };

  return (
    <RBACContext.Provider value={contextValue}>
      {children}
    </RBACContext.Provider>
  );
};

// 使用RBAC Hook
export const useRBAC = () => {
  return useContext(RBACContext);
};

// 受保护的路由组件
export const ProtectedRoute = ({ 
  requiredRoles = [], 
  redirectTo = "/", 
  spinner = true,
  noAccessComponent = null,
  children 
}) => {
  const { currentUserRole, isLoading, error } = useRBAC();

  if (isLoading) {
    if (spinner) {
      return (
        <Block name="loading-container" style={{ display: 'flex', height: '100%', alignItems: 'center', justifyContent: 'center' }}>
          <Spinner size={32} />
        </Block>
      );
    }
    return null;
  }

  if (error) {
    return (
      <div style={{ padding: '20px', color: '#d00' }}>
        权限加载错误: {error.message || '未知错误'}
      </div>
    );
  }

  // 检查是否有权限访问
  const hasAccess = requiredRoles.includes(currentUserRole);

  if (!hasAccess) {
    if (noAccessComponent) {
      return noAccessComponent;
    }
    return <Redirect to={redirectTo} />;
  }

  return children;
}; 