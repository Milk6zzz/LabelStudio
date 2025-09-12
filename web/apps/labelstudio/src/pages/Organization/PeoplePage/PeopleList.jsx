import { formatDistance } from "date-fns";
import { useCallback, useEffect, useState, useRef } from "react";
import { Dropdown, Pagination, Spinner, Userpic } from "../../../components";
import { usePage, usePageSize } from "../../../components/Pagination/Pagination";
import { useAPI } from "../../../providers/ApiProvider";
import { useRBAC } from "../../../components/RoleBasedAccessControl/RBACProvider";
import { Block, Elem } from "../../../utils/bem";
import { isDefined } from "../../../utils/helpers";
import "./PeopleList.scss";
import { CopyableTooltip } from "../../../components/CopyableTooltip/CopyableTooltip";
import { Button } from "../../../components";
import { confirm } from "../../../components/Modal/Modal";

// 角色映射显示
const ROLE_DISPLAY = {
  'owner': 'Owner',
  'admin': 'Administrator',
  'annotator': 'Annotator'
};

// 角色权限说明
const ROLE_DESCRIPTIONS = {
  'owner': '拥有最高权限，可以管理所有用户和角色',
  'admin': '可以管理Annotator用户，但不能管理Owner或其他Admin',
  'annotator': '仅能访问项目和进行标注工作，无管理权限'
};

// 可分配的角色选项
const ASSIGNABLE_ROLES = {
  'admin': 'Administrator',
  'annotator': 'Annotator'
};

export const PeopleList = ({ onSelect, selectedUser, defaultSelected }) => {
  const api = useAPI();
  const { isOwner, isAdmin, currentUserRole } = useRBAC();
  const [usersList, setUsersList] = useState([]);
  const [currentPage] = usePage("page", 1);
  const [currentPageSize] = usePageSize("page_size", 30);
  const [totalItems, setTotalItems] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [currentUserId, setCurrentUserId] = useState(null);
  const [isDeleting, setIsDeleting] = useState(false);
  const fetchingRef = useRef(false);

  // 获取当前用户ID
  useEffect(() => {
    const fetchCurrentUser = async () => {
      try {
        const user = await api.callApi("me");
        if (user && user.id) {
          setCurrentUserId(user.id);
        }
      } catch (error) {
        console.error("Failed to fetch current user:", error);
      }
    };
    
    fetchCurrentUser();
  }, [api]);

  const fetchUsers = useCallback(async (page, pageSize) => {
    // 防止重复请求
    if (fetchingRef.current) return;
    try {
      fetchingRef.current = true;
      setIsLoading(true);
      const response = await api.callApi("memberships", {
        params: {
          pk: 1,
          contributed_to_projects: 1,
          page,
          page_size: pageSize,
        },
      });

      if (response && response.results) {
        setUsersList(response.results);
        setTotalItems(response.count || 0);
      } else {
        setUsersList([]);
        setTotalItems(0);
      }
    } catch (error) {
      console.error("获取用户失败:", error);
      setUsersList([]);
      setTotalItems(0);
    } finally {
      setIsLoading(false);
      fetchingRef.current = false;
    }
  }, [api]);

  const selectUser = useCallback(
    (user) => {
      if (!user) return;
      
      if (selectedUser?.id === user.id) {
        onSelect?.(null);
      } else {
        onSelect?.(user);
      }
    },
    [selectedUser, onSelect],
  );
  
  // 获取可供当前用户分配的角色列表
  const getAssignableRoles = useCallback((currentRole, memberRole) => {
    if (!currentRole || !memberRole) return {};
    
    // 只有Owner可以分配角色
    if (currentRole === 'owner') {
      if (memberRole !== 'owner') {
        return ASSIGNABLE_ROLES;
      }
      return {}; // 不能修改Owner角色
    }
    
    // Admin只能查看角色，不能修改
    return {};
  }, []);
  
  // 处理角色更新
  const handleRoleChange = useCallback(async (member, newRole) => {
    // 安全检查
    if (!member || !member.user || !member.user.id || !newRole || isDeleting) {
      console.warn('无效的角色更新请求:', { member, newRole });
      return;
    }
    
    try {
      // 设置加载状态
      setIsLoading(true);
      
      // 记录当前角色以便回滚
      const originalRole = member.role;
      const userId = member.user.id;
      
      // 立即在UI中更新角色，提供快速反馈
      setUsersList(prevList => 
        prevList.map(item => {
          if (item.user && item.user.id === userId) {
            return { ...item, role: newRole };
          }
          return item;
        })
      );
      
      // 调用API更新角色
      const result = await api.callApi("updateMemberRole", {
        params: {
          pk: 1,
          user_pk: userId
        },
        body: { role: newRole }
      });
      
      if (result && result.error) {
        // 如果API调用失败，回滚UI更改并显示错误
        console.error("更新角色失败:", result.error);
        
        // 使用confirm显示错误信息
        confirm({
          title: "角色更新失败",
          body: (
            <div>
              <p>更新用户角色失败:</p>
              <p style={{ color: '#d32f2f', marginTop: '8px' }}>{result.error?.detail || '未知错误'}</p>
            </div>
          ),
          okText: "确定"
        });
        
        // 回滚UI状态
        setUsersList(prevList => 
          prevList.map(item => {
            if (item.user && item.user.id === userId) {
              return { ...item, role: originalRole };
            }
            return item;
          })
        );
        
        // 重新加载数据
        await fetchUsers(currentPage, currentPageSize);
      } else {
        // 成功更新角色后，重新获取最新数据
        await fetchUsers(currentPage, currentPageSize);
      }
    } catch (error) {
      console.error("更新角色失败:", error);
      
      // 显示错误对话框
      confirm({
        title: "角色更新失败",
        body: (
          <div>
            <p>更新用户角色时发生错误:</p>
            <p style={{ color: '#d32f2f', marginTop: '8px' }}>{error?.message || '未知错误'}</p>
          </div>
        ),
        okText: "确定"
      });
      
      // 重新加载数据
      await fetchUsers(currentPage, currentPageSize);
    } finally {
      setIsLoading(false);
    }
  }, [api, fetchUsers, currentPage, currentPageSize, isDeleting]);
  
  // 处理删除用户
  const handleDeleteUser = useCallback(async (member) => {
    if (!member || !member.user || isDeleting) return;
    
    try {
      setIsDeleting(true);
      
      // 记录将要删除的用户ID，用于本地UI立即更新
      const userIdToDelete = member.user.id;
      
      // 立即从UI中移除用户，提供快速反馈
      setUsersList(prevList => 
        prevList.filter(item => item.user && item.user.id !== userIdToDelete)
      );
      
      // 如果当前选中的是被删除的用户，清除选择
      if (selectedUser && selectedUser.id === userIdToDelete) {
        onSelect?.(null);
      }
      
      // 调用API删除用户
      const result = await api.callApi("deleteMember", {
        params: {
          pk: 1,
          user_pk: userIdToDelete
        },
      });
      
      if (result && result.error) {
        // 如果API调用失败，显示错误并重新加载数据
        console.error("删除用户失败:", result.error);
        
        // 使用confirm显示错误信息
        confirm({
          title: "删除失败",
          body: `删除用户失败: ${result.error?.detail || '未知错误'}`,
          okText: "确定",
          cancelText: null
        });
        
        // 重新加载数据
        await fetchUsers(currentPage, currentPageSize);
      } else {
        // 更新总条目数
        setTotalItems(prev => Math.max(0, prev - 1));
        
        // 可选：显示成功消息
        console.log("用户删除成功");
      }
    } catch (error) {
      console.error("删除用户失败:", error);
      
      // 显示错误对话框
      confirm({
        title: "删除失败",
        body: `删除用户时发生错误: ${error?.message || '未知错误'}`,
        okText: "确定",
        cancelText: null
      });
      
      // 重新加载数据
      await fetchUsers(currentPage, currentPageSize);
    } finally {
      setIsDeleting(false);
    }
  }, [api, fetchUsers, currentPage, currentPageSize, selectedUser, onSelect, isDeleting]);
  
  // 显示删除确认框
  const showDeleteConfirm = useCallback((member) => {
    if (!member || !member.user) return;
    
    // 使用confirm函数代替Modal组件
    confirm({
      title: "确认删除",
      body: `确定要删除用户 ${member.user.email || ''} 吗？此操作将从数据库中永久删除该用户，无法恢复。`,
      buttonLook: "danger",
      okText: "删除",
      cancelText: "取消",
      onOk: () => handleDeleteUser(member),
      onCancel: () => {}
    });
  }, [handleDeleteUser]);
  
  // 处理用户行点击事件
  const handleUserRowClick = useCallback((user, e) => {
    if (!user) return;
    
    // 检查点击来源，如果是按钮或下拉菜单则不选择用户
    const isFromButton = e.target.closest('button');
    const isFromDropdown = e.target.closest('.dropdown-ls');
    
    if (isFromButton || isFromDropdown) {
      return;
    }
    
    selectUser(user);
  }, [selectUser]);

  useEffect(() => {
    fetchUsers(currentPage, currentPageSize);
  }, [fetchUsers, currentPage, currentPageSize]);

  useEffect(() => {
    if (isDefined(defaultSelected) && usersList && usersList.length > 0) {
      const selected = usersList.find(({ user }) => user && user.id === Number(defaultSelected));
      if (selected && selected.user) selectUser(selected.user);
    }
  }, [usersList, defaultSelected, selectUser]);

  const renderRoleDisplay = useCallback((role) => {
    return ROLE_DISPLAY[role] || 'Unknown Role';
  }, []);

  // 显示角色切换确认对话框
  const showRoleChangeConfirm = useCallback((member, newRole, roleLabel) => {
    if (!member || !member.user || !newRole) return;

    const userEmail = member.user.email || '未知用户';
    const description = ROLE_DESCRIPTIONS[newRole] || '';

    confirm({
      title: "确认角色变更",
      body: (
        <div>
          <p>确定要将用户 <strong>{userEmail}</strong> 的角色更改为 <strong>{roleLabel}</strong> 吗？</p>
          <p style={{ marginTop: '8px' }}>{description}</p>
        </div>
      ),
      okText: "确认",
      cancelText: "取消",
      onOk: () => handleRoleChange(member, newRole)
    });
  }, [handleRoleChange]);

  return (
    <>
      <Block name="people-list">
        <Elem name="wrapper">
          {isLoading ? (
            <Elem name="loading">
              <Spinner size={36} />
            </Elem>
          ) : usersList && usersList.length > 0 ? (
            <Elem name="users">
              <Elem name="header">
                <Elem name="column" mix="avatar" />
                <Elem name="column" mix="email">
                  Email
                </Elem>
                <Elem name="column" mix="name">
                  Name
                </Elem>
                <Elem name="column" mix="last-activity">
                  Last Activity
                </Elem>
                <Elem name="column" mix="role">
                  Role
                </Elem>
              </Elem>
              <Elem name="body">
                {usersList.map((member) => {
                  if (!member || !member.user) return null;
                  
                  const { user, role } = member;
                  const active = selectedUser && user.id === selectedUser.id;
                  
                  // 检查是否可以编辑角色
                  const canEditRole = isOwner && member.user.id !== currentUserId && role !== 'owner';
                  
                  // 检查是否可以删除用户
                  const canDelete = 
                    // 只有Owner可以删除除自己外的所有用户
                    (isOwner && currentUserId && member.user.id !== currentUserId);
                                  
                  // 获取可分配的角色
                  const assignableRoles = getAssignableRoles(currentUserRole, role);
                  const hasAssignableRoles = Object.keys(assignableRoles).length > 0;

                  return (
                    <Elem key={`user-${user.id}`} name="user" mod={{ active }} onClick={(e) => handleUserRowClick(user, e)}>
                      <Elem name="field" mix="avatar">
                        <CopyableTooltip title={`User ID: ${user.id}`} textForCopy={user.id}>
                          <Userpic user={user} style={{ width: 28, height: 28 }} />
                        </CopyableTooltip>
                      </Elem>
                      <Elem name="field" mix="email">
                        {user.email || ''}
                      </Elem>
                      <Elem name="field" mix="name">
                        {`${user.first_name || ''} ${user.last_name || ''}`.trim() || '-'}
                      </Elem>
                      <Elem name="field" mix="last-activity">
                        {user.last_activity ? formatDistance(new Date(user.last_activity), new Date(), { addSuffix: true }) : '-'}
                      </Elem>
                      <Elem name="field" mix="role">
                        <Elem name="role-info">
                          {hasAssignableRoles ? (
                            <div onClick={(e) => e.stopPropagation()}>
                              <select 
                                className="role-select" 
                                value={role}
                                onChange={(e) => {
                                  const newRole = e.target.value;
                                  if (newRole === role) return;
                                  
                                  const roleLabel = ASSIGNABLE_ROLES[newRole] || newRole;
                                  showRoleChangeConfirm(member, newRole, roleLabel);
                                }}
                              >
                                <option value={role}>
                                  {renderRoleDisplay(role)}
                                </option>
                                {Object.entries(assignableRoles).map(([roleKey, roleLabel]) => (
                                  <option key={roleKey} value={roleKey}>
                                    {roleLabel}
                                  </option>
                                ))}
                              </select>
                            </div>
                          ) : (
                            <div className={`role-badge role-badge-${role}`}>
                              {renderRoleDisplay(role)}
                            </div>
                          )}
                        </Elem>
                        
                        {canDelete && (
                          <Elem name="delete-button">
                            <button
                              onClick={(e) => {
                                if (e && e.preventDefault) e.preventDefault();
                                if (e && e.stopPropagation) e.stopPropagation();
                                showDeleteConfirm(member);
                              }}
                              style={{ 
                                backgroundColor: '#e53935', 
                                color: 'white',
                                padding: '4px 10px',
                                borderRadius: '4px',
                                border: 'none',
                                cursor: 'pointer',
                                fontSize: '14px',
                                fontWeight: 'normal'
                              }}
                            >
                              Delete
                            </button>
                          </Elem>
                        )}
                      </Elem>
                    </Elem>
                  );
                })}
              </Elem>
            </Elem>
          ) : (
            <div style={{ padding: "20px", textAlign: "center" }}>No users found</div>
          )}
        </Elem>
        {!isLoading && usersList && usersList.length > 0 && (
          <Pagination
            page={currentPage}
            urlParamName="page"
            totalItems={totalItems}
            pageSize={currentPageSize}
            pageSizeOptions={[30, 50, 100]}
            onPageLoad={fetchUsers}
            style={{ paddingTop: 16 }}
          />
        )}
      </Block>
    </>
  );
};
