import React, { useState, useEffect, useCallback } from "react";
import { Button } from "../../components";
import { Block, Elem } from "../../utils/bem";
import { useAPI } from "../../providers/ApiProvider";
import { Spinner } from "../../components/Spinner/Spinner";
import { Oneof } from "../../components/Oneof/Oneof";
import { useContextProps } from "../../providers/RoutesProvider";
import "./AssignPage.scss";
import { Modal, useModalControls } from "../../components/Modal/ModalPopup";
import { Space } from "../../components/Space/Space";
import { ProtectedRoute, useRBAC } from "../../components/RoleBasedAccessControl/RBACProvider";
import { NoAccess } from "../../components/NoAccess/NoAccess";

const AssignPageComponent = () => {
  const api = useAPI();
  const { currentUserRole, isOwner, isAdmin, isLoading } = useRBAC();
  const setContextProps = useContextProps();
  const [projects, setProjects] = useState([]);
  const [workspaces, setWorkspaces] = useState([]);
  const [selectedWorkspace, setSelectedWorkspace] = useState(null);
  const [selectedProjects, setSelectedProjects] = useState([]);
  const [expandedProjects, setExpandedProjects] = useState(new Set());
  const [projectTasks, setProjectTasks] = useState({});
  const [networkState, setNetworkState] = useState("loading");
  const [assigning, setAssigning] = useState(false);
  const [creating, setCreating] = useState(false);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newWorkspaceName, setNewWorkspaceName] = useState("");
  
  // 工作区设置相关状态
  const [showSettingsModal, setShowSettingsModal] = useState(false);
  const [currentWorkspace, setCurrentWorkspace] = useState(null);
  const [workspaceMembers, setWorkspaceMembers] = useState([]);
  const [workspaceProjects, setWorkspaceProjects] = useState([]);
  const [allUsers, setAllUsers] = useState([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [filteredUsers, setFilteredUsers] = useState([]);
  const [loadingSettings, setLoadingSettings] = useState(false);
  const [showAddMemberModal, setShowAddMemberModal] = useState(false);
  const [selectedUsersToAdd, setSelectedUsersToAdd] = useState([]);
  const [showAssignProjectModal, setShowAssignProjectModal] = useState(false);
  const [selectedMember, setSelectedMember] = useState(null);
  const [selectedProjectsForMember, setSelectedProjectsForMember] = useState([]);
  const [projectSearchQuery, setProjectSearchQuery] = useState("");
  const [filteredProjects, setFilteredProjects] = useState([]);

  // 获取所有项目 - 用于分配的项目列表
  const fetchProjects = useCallback(async () => {
    try {
      setNetworkState("loading");
      
      console.log("开始获取项目数据...");
      const response = await api.callApi("projects", {
        params: {
          page_size: 1000,
        },
      });
      
      console.log("项目API响应:", response);
      
      const projectResults = response.results || [];
      setProjects(projectResults);
      setFilteredProjects(projectResults);
      setNetworkState("loaded");
      
      console.log("项目数据加载完成，共", projectResults.length, "个项目");
    } catch (error) {
      console.error("获取项目失败:", error);
      console.error("错误详情:", error.response?.data || error.message);
      setNetworkState("error");
      setProjects([]);
    }
  }, [api]);

  // 获取指定项目的任务数据
  const fetchProjectTasks = useCallback(async (projectId) => {
    if (projectTasks[projectId]) {
      return; // 已经加载过了
    }

    try {
      console.log(`开始获取项目 ${projectId} 的任务数据...`);
      const response = await api.callApi("assignableTasks", {
        params: {
          project: projectId,
          page_size: 1000,
        },
      });
      
      console.log(`项目 ${projectId} 任务数据:`, response);
      
      setProjectTasks(prev => ({
        ...prev,
        [projectId]: response || []
      }));
      
      console.log(`项目 ${projectId} 任务加载完成，共 ${response.length || 0} 个任务`);
    } catch (error) {
      console.error(`获取项目 ${projectId} 任务失败:`, error);
      setProjectTasks(prev => ({
        ...prev,
        [projectId]: []
      }));
    }
  }, [api, projectTasks]);

  // 获取所有工作区
  const fetchWorkspaces = useCallback(async () => {
    try {
      console.log("开始获取工作区数据...");
      const response = await api.callApi("workspaces", {
        params: {
          page_size: 1000,
        },
      });
      
      console.log("工作区API响应:", response);
      console.log("工作区数量:", response.results?.length || 0);
      setWorkspaces(response.results || []);
      console.log("工作区数据加载完成，共", response.results?.length || 0, "个工作区");
    } catch (error) {
      console.error("获取工作区失败:", error);
      console.error("错误详情:", error.response?.data || error.message);
      setWorkspaces([]);
    }
  }, [api]);

  // 获取所有用户
  const fetchAllUsers = useCallback(async (workspaceId) => {
    try {
      // 获取指定工作区的候选成员（仅标注员&未加入工作区）
      const response = await api.callApi("workspaceMemberCandidates", {
        params: {
          workspace: workspaceId,
          page_size: 1000,
        },
      });
      setAllUsers(response.results || []);
      setFilteredUsers(response.results || []);
    } catch (error) {
      console.error("获取用户列表失败:", error);
      setAllUsers([]);
      setFilteredUsers([]);
    }
  }, [api]);
  
  // 处理搜索用户
  const handleSearchUser = useCallback((query) => {
    setSearchQuery(query);
    if (!query.trim()) {
      setFilteredUsers(allUsers);
      return;
    }
    
    const lowercaseQuery = query.toLowerCase();
    const filtered = allUsers.filter(user => 
      (user.username && user.username.toLowerCase().includes(lowercaseQuery)) ||
      (user.email && user.email.toLowerCase().includes(lowercaseQuery))
    );
    setFilteredUsers(filtered);
  }, [allUsers]);

  // 获取工作区成员
  const fetchWorkspaceMembers = useCallback(async (workspaceId) => {
    try {
      const response = await api.callApi("workspaceMembers", {
        params: {
          workspace: workspaceId,
          page_size: 1000,
        },
      });
      setWorkspaceMembers(response.results || []);
    } catch (error) {
      console.error("获取工作区成员失败:", error);
      setWorkspaceMembers([]);
    }
  }, [api]);

  // 获取工作区项目
  const fetchWorkspaceProjects = useCallback(async (workspaceId) => {
    try {
      const response = await api.callApi("workspaceProjects", {
        params: {
          workspace: workspaceId,
          page_size: 1000,
        },
      });
      setWorkspaceProjects(response.results || []);
    } catch (error) {
      console.error("获取工作区项目失败:", error);
      setWorkspaceProjects([]);
    }
  }, [api]);

  // 打开工作区设置
  const handleOpenSettings = async (workspace) => {
    setCurrentWorkspace(workspace);
    setShowSettingsModal(true);
    setLoadingSettings(true);
    setSearchQuery(""); // 重置搜索查询
    
    try {
      await Promise.all([
        fetchWorkspaceMembers(workspace.id),
        fetchWorkspaceProjects(workspace.id),
        fetchAllUsers(workspace.id)
      ]);
    } catch (error) {
      console.error("加载工作区设置数据失败:", error);
    } finally {
      setLoadingSettings(false);
    }
  };

  // 批量添加工作区成员
  const handleAddMembers = async () => {
    if (selectedUsersToAdd.length === 0) {
      alert("请先选择要添加的成员");
      return;
    }
    
    console.log("开始添加成员，选中的用户:", selectedUsersToAdd);
    console.log("当前工作区:", currentWorkspace);
    
    try {
      // 批量添加成员
      for (const userId of selectedUsersToAdd) {
        console.log(`正在添加用户 ${userId} 到工作区 ${currentWorkspace.id}`);
        
        const requestData = {
          workspace_id: currentWorkspace.id,
          user_id: userId,
          role: 'annotator'
        };
        
        console.log("发送的请求数据:", requestData);
        
        const response = await api.callApi("addWorkspaceMember", {
          body: requestData,
        });
        
        console.log("API响应:", response);
      }
      
      // 刷新成员列表
      await fetchWorkspaceMembers(currentWorkspace.id);
      // 重新获取候选用户（排除已添加的）
      await fetchAllUsers(currentWorkspace.id);
      // 清空选择并关闭弹窗
      setSelectedUsersToAdd([]);
      setShowAddMemberModal(false);
      alert(`成功添加 ${selectedUsersToAdd.length} 个成员`);
    } catch (error) {
      console.error("添加成员失败:", error);
      console.error("错误详情:", error.response);
      alert("添加成员失败: " + (error.response?.data?.error || error.message));
    }
  };

  // 删除工作区成员
  const handleRemoveMember = async (memberId) => {
    console.log("handleRemoveMember: 开始删除成员");
    console.log("handleRemoveMember: memberId =", memberId);
    console.log("handleRemoveMember: currentWorkspace =", currentWorkspace);
    
    const confirmDelete = window.confirm("确认删除该成员吗？");
    if (!confirmDelete) {
      console.log("handleRemoveMember: 用户取消删除");
      return;
    }
    
    try {
      console.log("handleRemoveMember: 调用删除API");
      const response = await api.callApi("removeWorkspaceMember", {
        params: { pk: memberId }
      });
      console.log("handleRemoveMember: 删除API响应:", response);
      
      console.log("handleRemoveMember: 刷新成员列表");
      await fetchWorkspaceMembers(currentWorkspace.id);
      console.log("handleRemoveMember: 删除成功");
    } catch (error) {
      console.error("handleRemoveMember: 删除成员失败:", error);
      console.error("handleRemoveMember: 错误详情:", error.response?.data);
      alert("删除成员失败: " + (error.response?.data?.error || error.message));
    }
  };

  // 为标注员分配项目
  const handleAssignProjectsToMember = async () => {
    if (!selectedMember || selectedProjectsForMember.length === 0) return;
    
    try {
      await api.callApi("assignProjectsToMember", {
        method: "POST",
        body: {
          member_id: selectedMember.id,
          project_ids: selectedProjectsForMember
        },
      });
      await fetchWorkspaceProjects(currentWorkspace.id);
      setShowAssignProjectModal(false);
      setSelectedMember(null);
      setSelectedProjectsForMember([]);
    } catch (error) {
      console.error("分配项目失败:", error);
      alert("分配项目失败: " + (error.response?.data?.error || error.message));
    }
  };

  // 处理项目选择
  const handleProjectSelect = (projectId) => {
    setSelectedProjects(prev => {
      if (prev.includes(projectId)) {
        return prev.filter(id => id !== projectId);
      } else {
        return [...prev, projectId];
      }
    });
  };

  // 处理项目展开/收起
  const handleProjectExpand = (projectId) => {
    setExpandedProjects(prev => {
      const newSet = new Set(prev);
      if (newSet.has(projectId)) {
        newSet.delete(projectId);
      } else {
        newSet.add(projectId);
        // 展开时获取项目任务数据
        fetchProjectTasks(projectId);
      }
      return newSet;
    });
  };

  // 全选/取消全选项目
  const handleSelectAllProjects = () => {
    if (selectedProjects.length === filteredProjects.length) {
      setSelectedProjects([]);
    } else {
      setSelectedProjects(filteredProjects.map(project => project.id));
    }
  };

  // 执行分配 - 现在是分配项目而不是任务
  const handleAssign = async () => {
    if (!selectedWorkspace || selectedProjects.length === 0) {
      console.warn("分配取消: 未选择工作区或项目");
      return;
    }

    console.log("开始执行项目分配...");
    console.log("选中的工作区:", selectedWorkspace);
    console.log("选中的项目ID:", selectedProjects);

    setAssigning(true);
    try {
      // 使用真实的API调用分配项目
      const requestData = {
        project_ids: selectedProjects,
        target_workspace_id: selectedWorkspace.id,
        copy_mode: false, // 移动项目而不是复制
      };
      
      console.log("发送分配请求:", requestData);
      
      const response = await api.callApi("assignProjects", {
        method: "POST",
        body: requestData,
      });

      console.log("分配API响应:", response);

      if (response.success) {
        console.log("分配成功:", response);
        alert(`分配成功！已将 ${response.assigned_count} 个项目分配到工作区 "${selectedWorkspace.title || selectedWorkspace.name}"。\n\n注意：一个项目现在可以分配给多个工作区，如需分配给其他工作区，请重复此操作。`);
        
        // 清空选择
        setSelectedProjects([]);
        setSelectedWorkspace(null);
        
        // 重新获取项目列表以反映更改
        console.log("重新加载项目列表...");
        await fetchProjects();
        
      } else {
        console.error("分配失败:", response);
        throw new Error(response.message || "分配失败");
      }
    } catch (error) {
      console.error("分配项目时出错:", error);
      console.error("错误响应:", error.response?.data);
      
      // 显示具体的错误信息
      const errorMessage = error.response?.data?.error || error.message || "分配失败，请重试";
      console.error("最终错误信息:", errorMessage);
      alert(`分配失败: ${errorMessage}`);
    } finally {
      setAssigning(false);
      console.log("分配操作完成");
    }
  };

  const handleOpenCreateWorkspace = () => {
    setNewWorkspaceName("");
    setShowCreateModal(true);
  };

  const handleCreateWorkspace = async () => {
    if (!newWorkspaceName?.trim()) return;
    setCreating(true);
    try {
      const response = await api.callApi("createWorkspace", {
        method: "POST",
        body: { name: newWorkspaceName.trim() },
      });
      if (response && response.id) {
        setShowCreateModal(false);
        await fetchWorkspaces();
      } else {
        console.error("创建工作区失败:", response);
      }
    } catch (e) {
      console.error("创建工作区异常:", e);
    } finally {
      setCreating(false);
    }
  };

  const handleDeleteWorkspace = async (workspace) => {
    const confirmDelete = window.confirm(`确认删除工作区 "${workspace.title || workspace.name}" 吗？`);
    if (!confirmDelete) return;
    try {
      await api.callApi("deleteWorkspace", { params: { pk: workspace.id } });
      if (selectedWorkspace?.id === workspace.id) setSelectedWorkspace(null);
      await fetchWorkspaces();
    } catch (e) {
      console.error("删除工作区失败:", e);
    }
  };

  // 组件初始化时的调试信息
  useEffect(() => {
    console.log("=== 项目分配页面初始化 ===");
    console.log("API对象:", api);
    console.log("当前用户:", api?.user || "未知");
    console.log("============================");
  }, []);

  useEffect(() => {
    if (isOwner || isAdmin) {
      fetchProjects();
      fetchWorkspaces();
    }
  }, [fetchProjects, fetchWorkspaces, isOwner, isAdmin]);

  useEffect(() => {
    setContextProps({
      selectedCount: selectedProjects.length,
      workspaceSelected: !!selectedWorkspace,
    });
  }, [selectedProjects.length, selectedWorkspace, setContextProps]);
  
  // 处理项目搜索
  useEffect(() => {
    if (!projectSearchQuery.trim()) {
      setFilteredProjects(projects);
      return;
    }
    
    const lowercaseQuery = projectSearchQuery.toLowerCase();
    const filtered = projects.filter(project => 
      (project.title && project.title.toLowerCase().includes(lowercaseQuery)) ||
      (project.description && project.description.toLowerCase().includes(lowercaseQuery))
    );
    setFilteredProjects(filtered);
  }, [projectSearchQuery, projects]);

  // 添加调试日志来监控状态变化
  useEffect(() => {
    console.log("=== 状态更新 ===");
    console.log("网络状态:", networkState);
    console.log("项目列表状态:", {
      总数: projects.length,
      已选择: selectedProjects.length
    });
    console.log("工作区状态:", {
      总数: workspaces.length,
      已选择: selectedWorkspace?.title || "无"
    });
    
    // 详细的项目数据调试
    if (projects.length > 0) {
      console.log("前3个项目:", projects.slice(0, 3).map(project => ({
        id: project.id,
        title: project.title,
        task_count: project.task_number || 0
      })));
    }
    
    console.log("==================");
  }, [projects, workspaces, selectedProjects, selectedWorkspace, networkState]);

  // 如果RBAC还在加载中，显示加载状态
  if (isLoading) {
    return (
      <Block name="assign-page">
        <Spinner size={64} />
      </Block>
    );
  }

  // 检查用户权限
  const hasPermission = isOwner || isAdmin;

  // 如果没有权限，直接返回无权限页面
  if (!hasPermission) {
    return <NoAccess title="无权访问" description="只有组织的管理员或所有者才能访问项目分配页面" />;
  }

  return (
    <Block name="assign-page">
      <Oneof value={networkState}>
        <Elem name="loading" case="loading">
          <Spinner size={64} />
        </Elem>
        <Elem name="content" case="loaded">
          <Elem name="header">
            <h1>项目分配</h1>
            <p>选择项目并分配到相应的工作区</p>
          </Elem>
          
          <Elem name="main-content">
            {/* 左侧项目列表 */}
            <Elem name="projects-panel">
              <Elem name="panel-header">
                <h2>项目列表 ({filteredProjects.length}/{projects.length})</h2>
                <div className="search-container">
                  <input
                    type="text"
                    placeholder="搜索项目..."
                    value={projectSearchQuery}
                    onChange={(e) => setProjectSearchQuery(e.target.value)}
                    className="search-input"
                  />
                  {projectSearchQuery && (
                    <Button 
                      size="small"
                      look="outlined"
                      onClick={() => setProjectSearchQuery("")}
                      className="clear-search"
                    >
                      清除
                    </Button>
                  )}
                </div>
                <Button
                  size="small"
                  look={selectedProjects.length === filteredProjects.length ? "primary" : "outlined"}
                  onClick={handleSelectAllProjects}
                >
                  {selectedProjects.length === filteredProjects.length ? "取消全选" : "全选"}
                </Button>
              </Elem>
              
              <Elem name="projects-list">
                {filteredProjects.map((project) => {
                  const isExpanded = expandedProjects.has(project.id);
                  const tasks = projectTasks[project.id] || [];
                  
                  return (
                    <Elem
                      key={project.id}
                      name="project-item"
                      mod={{ selected: selectedProjects.includes(project.id) }}
                    >
                      <Elem name="project-header" onClick={() => handleProjectSelect(project.id)}>
                        <Elem name="project-checkbox">
                          <input
                            type="checkbox"
                            checked={selectedProjects.includes(project.id)}
                            onChange={() => handleProjectSelect(project.id)}
                          />
                        </Elem>
                        <Elem name="project-info">
                          <Elem name="project-title">{project.title}</Elem>
                          <Elem name="project-description">
                            {project.description || "无描述"}
                          </Elem>
                          <Elem name="project-stats">
                            任务数: {project.task_number || 0} | 
                            创建时间: {new Date(project.created_at).toLocaleDateString()}
                          </Elem>
                        </Elem>
                        <Elem 
                          name="expand-button"
                          onClick={(e) => {
                            e.stopPropagation();
                            handleProjectExpand(project.id);
                          }}
                        >
                          {isExpanded ? "▼" : "▶"}
                        </Elem>
                      </Elem>
                      
                      {isExpanded && (
                        <Elem name="project-tasks">
                          <Elem name="tasks-header">
                            <h4>项目数据 ({tasks.length})</h4>
                          </Elem>
                          <Elem name="tasks-list">
                            {tasks.length > 0 ? (
                              tasks.map((task) => (
                                <Elem key={task.id} name="task-item">
                                  <Elem name="task-id">任务 #{task.id}</Elem>
                                  <Elem name="task-data">
                                    {task.data?.text && (
                                      <span>文本: {normalizeFilename(task.data.text)}</span>
                                    )}
                                    {task.data?.image && (
                                      <span>图像: {getTaskFilename(task)}</span>
                                    )}
                                    {task.data && !task.data.text && !task.data.image && (
                                      <span>数据: {getTaskFilename(task) || "未知文件"}</span>
                                    )}
                                    {!task.data && (
                                      <span>无数据</span>
                                    )}
                                  </Elem>
                                  <Elem name="task-status">
                                    状态: {task.is_labeled ? "已标注" : "未标注"}
                                  </Elem>
                                </Elem>
                              ))
                            ) : (
                              <Elem name="no-tasks">
                                <p>该项目暂无任务数据</p>
                              </Elem>
                            )}
                          </Elem>
                        </Elem>
                      )}
                    </Elem>
                  );
                })}
                
                {projects.length === 0 && (
                  <Elem name="empty-projects">
                    <p>暂无项目</p>
                  </Elem>
                )}
              </Elem>
            </Elem>

            {/* 右侧工作区列表 */}
            <Elem name="workspaces-panel">
              <Elem name="panel-header">
                <h2>工作区列表</h2>
                <Button look="primary" size="small" onClick={handleOpenCreateWorkspace}>创建工作区</Button>
                {selectedWorkspace && (
                  <Elem name="selected-workspace">
                    已选择: {selectedWorkspace.title || selectedWorkspace.name}
                  </Elem>
                )}
              </Elem>
              
              <Elem name="workspaces-list">
                {workspaces.map((workspace) => (
                  <Elem
                    key={workspace.id}
                    name="workspace-item"
                    mod={{ selected: selectedWorkspace?.id === workspace.id }}
                  >
                    <Elem name="workspace-info" onClick={() => setSelectedWorkspace(workspace)}>
                      <Elem name="workspace-title">{workspace.title || workspace.name}</Elem>
                      <Elem name="workspace-description">
                        {workspace.description || "无描述"}
                      </Elem>
                      <Elem name="workspace-stats">
                        创建时间: {new Date(workspace.created_at).toLocaleDateString()}
                        {workspace.assigned_projects_count !== undefined && (
                          <span> | 已分配项目: {workspace.assigned_projects_count}</span>
                        )}
                      </Elem>
                    </Elem>
                    <Elem name="workspace-actions">
                      <Button 
                        size="compact" 
                        look="outlined" 
                        onClick={(e) => { 
                          e.stopPropagation(); 
                          handleOpenSettings(workspace); 
                        }}
                      >
                        设置
                      </Button>
                      <Button 
                        size="compact" 
                        look="destructive" 
                        onClick={(e) => { 
                          e.stopPropagation(); 
                          handleDeleteWorkspace(workspace); 
                        }}
                      >
                        删除
                      </Button>
                    </Elem>
                  </Elem>
                ))}
                
                {workspaces.length === 0 && (
                  <Elem name="empty-workspaces">
                    <p>暂无工作区</p>
                  </Elem>
                )}
              </Elem>
              
              {/* 分配按钮 */}
              <Elem name="assign-section">
                <Button
                  look="primary"
                  size="large"
                  disabled={!selectedWorkspace || selectedProjects.length === 0 || assigning}
                  onClick={handleAssign}
                >
                  {assigning ? "分配中..." : `分配 ${selectedProjects.length} 个项目`}
                </Button>
                
                {selectedProjects.length > 0 && selectedWorkspace && (
                  <Elem name="assign-summary">
                    将 {selectedProjects.length} 个项目分配到 "{selectedWorkspace.title || selectedWorkspace.name}"
                  </Elem>
                )}
              </Elem>
            </Elem>
          </Elem>

          {/* 创建工作区弹窗 */}
          {showCreateModal && (
            <Modal title="创建工作区" visible width={480} onHide={() => setShowCreateModal(false)}>
              <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                <label htmlFor="ws-name">名称</label>
                <input
                  id="ws-name"
                  type="text"
                  value={newWorkspaceName}
                  onChange={(e) => setNewWorkspaceName(e.target.value)}
                  placeholder="请输入工作区名称"
                  style={{ padding: "8px 10px", border: "1px solid #ddd", borderRadius: 4 }}
                />
              </div>
              <Modal.Footer>
                <Space align="end">
                  <Button onClick={() => setShowCreateModal(false)}>取消</Button>
                  <Button look="primary" onClick={handleCreateWorkspace} disabled={creating || !newWorkspaceName.trim()}>
                    {creating ? "保存中..." : "保存"}
                  </Button>
                </Space>
              </Modal.Footer>
            </Modal>
          )}

          {/* 工作区设置弹窗 */}
          {showSettingsModal && currentWorkspace && (
            <Modal 
              title={`工作区设置 - ${currentWorkspace.title || currentWorkspace.name}`} 
              visible 
              width={800} 
              onHide={() => setShowSettingsModal(false)}
            >
              {loadingSettings ? (
                <div style={{ display: "flex", justifyContent: "center", padding: "40px" }}>
                  <Spinner size={32} />
                </div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: "20px" }}>
                  {/* 工作区成员管理 */}
                  <div>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "12px" }}>
                      <h3>工作区成员 ({workspaceMembers.length})</h3>
                      <Button size="small" look="primary" onClick={() => setShowAddMemberModal(true)}>
                        添加成员
                      </Button>
                    </div>
                    <div style={{ border: "1px solid #ddd", borderRadius: "4px", padding: "12px" }}>
                      {workspaceMembers.length > 0 ? (
                        workspaceMembers.map((member) => (
                          <div key={member.id} style={{ 
                            display: "flex", 
                            justifyContent: "space-between", 
                            alignItems: "flex-start", 
                            padding: "12px 0",
                            borderBottom: "1px solid #eee"
                          }}>
                            <div style={{ flex: 1 }}>
                              <div style={{ fontWeight: "bold", marginBottom: "4px" }}>
                                {member.member?.username || member.member?.email}
                              </div>
                              <div style={{ fontSize: "12px", color: "#666", marginBottom: "4px" }}>
                                角色: {member.role === 'admin' ? '管理员' : '标注员'} | 
                                加入时间: {new Date(member.joined_at).toLocaleDateString()}
                              </div>
                              {/* 显示已分配项目信息 */}
                              <div style={{ fontSize: "12px", color: "#007bff", marginBottom: "4px" }}>
                                已分配项目: {member.assigned_projects_count || 0} 个
                              </div>
                              {member.assigned_projects && member.assigned_projects.length > 0 && (
                                <div style={{ fontSize: "11px", color: "#28a745", background: "#f8f9fa", padding: "4px 8px", borderRadius: "4px", marginTop: "4px" }}>
                                  <div style={{ fontWeight: "600", marginBottom: "2px" }}>项目列表:</div>
                                  {member.assigned_projects.map((project, index) => (
                                    <div key={project.id} style={{ marginLeft: "8px", marginBottom: "2px" }}>
                                      • {project.title} ({project.status})
                                    </div>
                                  ))}
                                </div>
                              )}
                            </div>
                            <div style={{ display: "flex", gap: "8px", alignItems: "center" }}>
                              <Button 
                                size="compact" 
                                look="outlined"
                                onClick={() => {
                                  setSelectedMember(member);
                                  setSelectedProjectsForMember(member.assigned_projects?.map(p => p.id) || []);
                                  setShowAssignProjectModal(true);
                                }}
                              >
                                分配项目
                              </Button>
                              <Button 
                                size="compact" 
                                look="destructive" 
                                onClick={() => handleRemoveMember(member.id)}
                              >
                                删除
                              </Button>
                            </div>
                          </div>
                        ))
                      ) : (
                        <p style={{ color: "#666", textAlign: "center" }}>暂无成员</p>
                      )}
                    </div>
                  </div>

                  {/* 工作区项目列表 */}
                  <div>
                    <h3>已分配项目 ({workspaceProjects.length})</h3>
                    <div style={{ border: "1px solid #ddd", borderRadius: "4px", padding: "12px" }}>
                      {workspaceProjects.length > 0 ? (
                        workspaceProjects.map((ap) => {
                          const proj = ap.project || {};
                          const isExpanded = expandedProjects.has(proj.id);
                          const tasks = projectTasks[proj.id] || [];
                          return (
                            <div key={ap.id} style={{ borderBottom: "1px solid #eee", padding: "8px 0" }}>
                              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                                {/* 勾选框：用于在成员分配弹窗中可复用的选择 */}
                                <input
                                  type="checkbox"
                                  checked={selectedProjects.includes(proj.id)}
                                  onChange={(e) => {
                                    if (e.target.checked) setSelectedProjects(prev => [...prev, proj.id]);
                                    else setSelectedProjects(prev => prev.filter(id => id !== proj.id));
                                  }}
                                />
                                <div style={{ flex: 1 }}>
                                  <div style={{ fontWeight: "bold" }}>{proj.title}</div>
                                  <div style={{ fontSize: "12px", color: "#666" }}>
                                    任务数: {proj.task_number ?? tasks.length ?? 0} |
                                    创建时间: {proj.created_at ? new Date(proj.created_at).toLocaleDateString() : ''}
                                  </div>
                                </div>
                                <Button
                                  size="compact"
                                  look="outlined"
                                  onClick={() => handleProjectExpand(proj.id)}
                                >
                                  {isExpanded ? "收起" : "展开"}
                                </Button>
                              </div>
                              {isExpanded && (
                                <div style={{ padding: "8px 12px", background: "#fafafa", marginTop: 8, borderRadius: 4 }}>
                                  <div style={{ marginBottom: 6, fontWeight: 600 }}>项目数据（{tasks.length}）</div>
                                  {tasks.length > 0 ? (
                                    tasks.map((task) => (
                                      <div key={task.id} style={{ border: "1px solid #eee", borderRadius: 4, padding: 8, marginBottom: 6 }}>
                                        <div style={{ fontWeight: 600 }}>任务 #{task.id}</div>
                                        <div style={{ color: "#666" }}>
                                          {task.data?.text && (<span>文本: {task.data.text.substring(0, 100)}...</span>)}
                                          {task.data?.image && (<span>图像: {(() => { try { return decodeURIComponent(task.data.image).split(/[\\/]/).pop(); } catch(_) { return (task.data.image || '').split(/[\\/]/).pop(); } })()}</span>)}
                                          {task.data && !task.data.text && !task.data.image && (<span>数据: {"{"}{(() => { try { const vals = Object.values(task.data).filter(v => typeof v === "string"); const candidate = vals.find(v => /\\|\//.test(v)) || vals[0] || ""; return decodeURIComponent(candidate).split(/[\\/]/).pop() || "未知文件"; } catch(_) { const vals = Object.values(task.data).filter(v => typeof v === "string"); const candidate = vals.find(v => /\\|\//.test(v)) || vals[0] || ""; return (candidate.split(/[\\/]/).pop()) || "未知文件"; } })()}{"}"}</span>)}
                                          {!task.data && (<span>无数据</span>)}
                                        </div>
                                        <div style={{ fontSize: 12, color: "#9ca3af" }}>
                                          状态: {task.is_labeled ? "已标注" : "未标注"}
                                        </div>
                                      </div>
                                    ))
                                  ) : (
                                    <div style={{ color: "#666" }}>该项目暂无任务数据</div>
                                  )}
                                </div>
                              )}
                            </div>
                          );
                        })
                      ) : (
                        <p style={{ color: "#666", textAlign: "center" }}>暂无分配的项目</p>
                      )}
                    </div>
                  </div>

                  {/* 为标注员分配项目 */}
                  <div>
                    {/* <h3>为标注员分配项目</h3>
                    <div style={{ border: "1px solid #ddd", borderRadius: "4px", padding: "12px" }}>
                      {workspaceMembers.filter(m => m.role === 'annotator').length > 0 ? (
                        <div>
                          <p style={{ marginBottom: "12px", fontSize: "14px" }}>
                            选择标注员并为其分配项目
                          </p>
                          <Button 
                            size="small" 
                            look="outlined" 
                            onClick={() => setShowAssignProjectModal(true)}
                          >
                            分配项目
                          </Button>
                        </div>
                      ) : (
                        <p style={{ color: "#666", textAlign: "center" }}>暂无标注员，请先添加标注员</p>
                      )}
                    </div> */}
                  </div>
                </div>
              )}
            </Modal>
          )}

          {/* 添加成员弹窗 */}
          {showAddMemberModal && (
            <Modal title="添加工作区成员" visible width={600} onHide={() => {
              setShowAddMemberModal(false);
              setSelectedUsersToAdd([]);
              setSearchQuery("");
            }}>
              <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
                <div>
                  <h4 style={{ margin: "0 0 12px 0" }}>可添加的标注员列表</h4>
                  
                  {/* 搜索用户组件 */}
                  <div style={{ marginBottom: "12px" }}>
                    <div style={{ 
                      display: "flex", 
                      alignItems: "center", 
                      border: "1px solid #ddd", 
                      borderRadius: "4px", 
                      padding: "4px 8px",
                      backgroundColor: "#fff"
                    }}>
                      <span style={{ marginRight: "8px" }}>
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                          <path d="M15.5 14H14.71L14.43 13.73C15.41 12.59 16 11.11 16 9.5C16 5.91 13.09 3 9.5 3C5.91 3 3 5.91 3 9.5C3 13.09 5.91 16 9.5 16C11.11 16 12.59 15.41 13.73 14.43L14 14.71V15.5L19 20.49L20.49 19L15.5 14ZM9.5 14C7.01 14 5 11.99 5 9.5C5 7.01 7.01 5 9.5 5C11.99 5 14 7.01 14 9.5C14 11.99 11.99 14 9.5 14Z" fill="#999"/>
                        </svg>
                      </span>
                      <input 
                        type="text" 
                        placeholder="搜索用户名或邮箱" 
                        value={searchQuery}
                        onChange={(e) => handleSearchUser(e.target.value)}
                        style={{ 
                          border: "none", 
                          outline: "none", 
                          width: "100%", 
                          fontSize: "14px",
                          padding: "8px 0"
                        }}
                      />
                      {searchQuery && (
                        <button 
                          onClick={() => handleSearchUser("")}
                          style={{ 
                            background: "none", 
                            border: "none", 
                            cursor: "pointer", 
                            padding: "0 4px"
                          }}
                        >
                          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                            <path d="M19 6.41L17.59 5L12 10.59L6.41 5L5 6.41L10.59 12L5 17.59L6.41 19L12 13.41L17.59 19L19 17.59L13.41 12L19 6.41Z" fill="#999"/>
                          </svg>
                        </button>
                      )}
                    </div>
                  </div>
                  
                  {/* 搜索结果统计 */}
                  {searchQuery && (
                    <div style={{ 
                      marginBottom: "8px", 
                      fontSize: "13px", 
                      color: "#666" 
                    }}>
                      找到 {filteredUsers.length} 个匹配的用户
                    </div>
                  )}
                  
                  <div style={{ 
                    border: "1px solid #ddd", 
                    borderRadius: 4, 
                    padding: "12px",
                    maxHeight: "300px",
                    overflowY: "auto",
                    backgroundColor: "#fafafa"
                  }}>
                    {filteredUsers.length > 0 ? (
                      filteredUsers.map(user => (
                        <div key={user.id} style={{ 
                          display: "flex", 
                          alignItems: "center", 
                          padding: "8px 0",
                          borderBottom: "1px solid #eee"
                        }}>
                          <input
                            type="checkbox"
                            id={`user-${user.id}`}
                            checked={selectedUsersToAdd.includes(user.id)}
                            onChange={(e) => {
                              if (e.target.checked) {
                                setSelectedUsersToAdd(prev => [...prev, user.id]);
                              } else {
                                setSelectedUsersToAdd(prev => prev.filter(id => id !== user.id));
                              }
                            }}
                          />
                          <label htmlFor={`user-${user.id}`} style={{ 
                            marginLeft: "8px", 
                            flex: 1,
                            cursor: "pointer",
                            display: "flex",
                            flexDirection: "column"
                          }}>
                            <div style={{ fontWeight: "bold" }}>{user.username}</div>
                            <div style={{ fontSize: "12px", color: "#666" }}>{user.email}</div>
                          </label>
                        </div>
                      ))
                    ) : (
                      <p style={{ color: "#666", textAlign: "center", margin: "20px 0" }}>
                        {searchQuery ? `没有找到匹配"${searchQuery}"的用户` : "暂无可添加的标注员"}
                      </p>
                    )}
                  </div>
                </div>
                
                {selectedUsersToAdd.length > 0 && (
                  <div style={{ 
                    backgroundColor: "#e3f2fd", 
                    padding: "12px", 
                    borderRadius: "4px",
                    fontSize: "14px"
                  }}>
                    已选择 <strong>{selectedUsersToAdd.length}</strong> 个标注员，将以"标注员"角色添加到工作区
                  </div>
                )}
              </div>
              <Modal.Footer>
                <Space align="end">
                  <Button onClick={() => {
                    setShowAddMemberModal(false);
                    setSelectedUsersToAdd([]);
                  }}>取消</Button>
                  <Button 
                    look="primary" 
                    onClick={handleAddMembers}
                    disabled={selectedUsersToAdd.length === 0}
                  >
                    添加成员 ({selectedUsersToAdd.length})
                  </Button>
                </Space>
              </Modal.Footer>
            </Modal>
          )}

          {/* 为标注员分配项目弹窗 */}
          {showAssignProjectModal && (
            <Modal title="为标注员分配项目" visible width={600} onHide={() => setShowAssignProjectModal(false)}>
              <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
                <div>
                  <label>选择标注员</label>
                  <select 
                    style={{ 
                      width: "100%", 
                      padding: "8px 10px", 
                      border: "1px solid #ddd", 
                      borderRadius: 4,
                      marginTop: "4px"
                    }}
                    onChange={(e) => {
                      const memberId = e.target.value;
                      if (memberId) {
                        const member = workspaceMembers.find(m => m.id == memberId);
                        setSelectedMember(member);
                      }
                    }}
                  >
                    <option value="">请选择标注员</option>
                    {workspaceMembers
                      .filter(member => member.role === 'annotator')
                      .map(member => (
                        <option key={member.id} value={member.id}>
                          {member.member?.username || member.member?.email}
                        </option>
                      ))
                    }
                  </select>
                </div>

                {selectedMember && (
                  <div>
                    <label>选择要分配的项目</label>
                    
                    {/* 显示当前已分配的项目 */}
                    {selectedMember.assigned_projects && selectedMember.assigned_projects.length > 0 && (
                      <div style={{ 
                        backgroundColor: "#e8f5e8", 
                        padding: "8px 12px", 
                        borderRadius: "4px",
                        marginBottom: "8px",
                        fontSize: "12px"
                      }}>
                        <div style={{ fontWeight: "600", marginBottom: "4px", color: "#28a745" }}>
                          当前已分配项目 ({selectedMember.assigned_projects.length} 个):
                        </div>
                        {selectedMember.assigned_projects.map((project) => (
                          <div key={project.id} style={{ marginLeft: "8px", color: "#28a745" }}>
                            • {project.title} ({project.status})
                          </div>
                        ))}
                      </div>
                    )}
                    
                    <div style={{ 
                      border: "1px solid #ddd", 
                      borderRadius: 4, 
                      padding: "8px",
                      maxHeight: "200px",
                      overflowY: "auto"
                    }}>
                      {workspaceProjects.map((project) => {
                        const isAlreadyAssigned = selectedMember.assigned_projects?.some(p => p.id === project.project.id);
                        return (
                          <div key={project.id} style={{ 
                            display: "flex", 
                            alignItems: "center", 
                            padding: "4px 0",
                            opacity: isAlreadyAssigned ? 0.6 : 1
                          }}>
                            <input
                              type="checkbox"
                              id={`project-${project.id}`}
                              checked={selectedProjectsForMember.includes(project.project.id)}
                              onChange={(e) => {
                                if (e.target.checked) {
                                  setSelectedProjectsForMember(prev => [...prev, project.project.id]);
                                } else {
                                  setSelectedProjectsForMember(prev => prev.filter(id => id !== project.project.id));
                                }
                              }}
                            />
                            <label htmlFor={`project-${project.id}`} style={{ marginLeft: "8px" }}>
                              {project.project.title}
                              {isAlreadyAssigned && (
                                <span style={{ color: "#28a745", fontSize: "11px", marginLeft: "4px" }}>
                                  (已分配)
                                </span>
                              )}
                            </label>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}

                {selectedMember && selectedProjectsForMember.length > 0 && (
                  <div style={{ 
                    backgroundColor: "#f5f5f5", 
                    padding: "12px", 
                    borderRadius: "4px",
                    fontSize: "14px"
                  }}>
                    将为标注员 <strong>{selectedMember.member?.username || selectedMember.member?.email}</strong> 
                    分配 <strong>{selectedProjectsForMember.length}</strong> 个项目
                  </div>
                )}
              </div>
              <Modal.Footer>
                <Space align="end">
                  <Button onClick={() => setShowAssignProjectModal(false)}>取消</Button>
                  <Button 
                    look="primary" 
                    onClick={handleAssignProjectsToMember}
                    disabled={!selectedMember || selectedProjectsForMember.length === 0}
                  >
                    确认分配
                  </Button>
                </Space>
              </Modal.Footer>
            </Modal>
          )}

        </Elem>
        
        <Elem name="error" case="error">
          <p>加载失败，请重试</p>
          <Button onClick={() => {
            fetchProjects();
            fetchWorkspaces();
          }}>
            重试
          </Button>
        </Elem>
      </Oneof>
    </Block>
  );
};

// 将组件转换为页面对象，匹配项目的路由模式
export const AssignPage = {
  title: "Assign",
  path: "/assign",
  exact: true,
  component: AssignPageComponent,
  context: ({ selectedCount, workspaceSelected }) => {
    if (selectedCount > 0 && workspaceSelected) {
      return (
        <div style={{ display: "flex", alignItems: "center", gap: "8px", fontSize: "14px" }}>
          <span>已选择 {selectedCount} 个项目</span>
        </div>
      );
    }
    return null;
  },
};

// 统一的文件名清理函数：去除路径、查询、花括号和前缀哈希
const normalizeFilename = (raw) => {
  if (!raw) return "";
  let name = raw;
  try { name = decodeURIComponent(name); } catch (e) {}
  // 取基础文件名
  name = String(name).split(/[\\\/]/).pop();
  // 去掉花括号
  name = name.replace(/^\{+|\}+$/g, "");
  // 去掉查询或片段
  name = name.split(/[?#]/)[0];
  // 去掉常见的哈希/UUID/时间戳前缀
  name = name.replace(/^(?:[0-9a-f]{32}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|[0-9a-f]{6,}|\d{8,})[-_]/i, "");
  return name;
};

// 从任务对象提取文件名（优先使用后端提供的 file_name）
const getTaskFilename = (task) => {
  const data = task?.data || {};
  const fromSerializer = task?.file_name;
  if (fromSerializer) return normalizeFilename(fromSerializer);
  if (typeof data.image === "string") return normalizeFilename(data.image);
  if (typeof data.text === "string") return normalizeFilename(data.text);
  const vals = Object.values(data).filter(v => typeof v === "string");
  const candidate = vals.find(v => /\\|\//.test(v)) || vals[0] || "";
  return normalizeFilename(candidate);
};