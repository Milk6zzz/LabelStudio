import { useState, useEffect, useCallback } from 'react';
import { useHistory } from 'react-router';
import { useAPI } from '../../../providers/ApiProvider';

export const useTaskData = () => {
  const api = useAPI();
  const history = useHistory();
  const [tasks, setTasks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [filters, setFilters] = useState({
    status: 'all',
    search: ''
  });
  const [isMounted, setIsMounted] = useState(true);
  
  // 项目名称缓存
  const [projectNames, setProjectNames] = useState({});
  
  // 获取项目名称的函数
  const getProjectName = useCallback(async (projectId) => {
    console.log('=== 获取项目名称调试 ===');
    console.log('请求项目ID:', projectId);
    console.log('当前缓存:', projectNames);
    
    if (!projectId || projectNames[projectId]) {
      console.log('使用缓存的项目名称:', projectNames[projectId]);
      return projectNames[projectId] || `项目 #${projectId}`;
    }
    
          try {
        console.log('调用API获取项目名称:', `projects/${projectId}`);
        const response = await api.callApi('project', { params: { pk: projectId } });
        console.log('API响应:', response);
      
      if (response && response.title) {
        const newProjectNames = { ...projectNames, [projectId]: response.title };
        setProjectNames(newProjectNames);
        console.log('✅ 成功获取项目名称:', response.title);
        console.log('更新缓存:', newProjectNames);
        return response.title;
      } else {
        console.log('❌ API响应中没有title字段');
        console.log('完整响应:', response);
      }
    } catch (err) {
      console.error('❌ 获取项目名称失败:', err);
      console.log('错误详情:', {
        message: err.message,
        status: err.status,
        response: err.response
      });
    }
    
    console.log('⚠️ 返回默认项目名称:', `项目 #${projectId}`);
    return `项目 #${projectId}`;
  }, [api, projectNames]);

  // 获取任务数据
  const fetchTasks = useCallback(async () => {
    // 创建AbortController来取消请求
    const abortController = new AbortController();
    
    try {
      // 检查组件是否仍然挂载
      if (!isMounted) {
        console.log('组件已卸载，取消获取任务');
        return;
      }
      
      setLoading(true);
      setError(null);

      // 调用真实的API获取所有任务数据（不指定特定项目）
      let params = {
        page: 1,
        page_size: 100
        // 不指定 project 参数，让后端返回用户有权限的所有任务
      };
      
      // 如果状态不是'all'，则添加状态过滤
      if (filters.status !== 'all') {
        // 根据状态值设置相应的参数
        if (filters.status === 'pending') {
          params.is_labeled = 'false';
        } else if (filters.status === 'completed') {
          params.is_labeled = 'true';
        } else if (filters.status === 'in_progress') {
          // 对于进行中的状态，我们暂时使用is_labeled=false，因为可能没有annotation_status字段
          params.is_labeled = 'false';
        } else if (filters.status === 'in_progress') {
          // 对于进行中的状态，我们暂时使用is_labeled=false，因为可能没有annotation_status字段
          params.is_labeled = 'false';
        }
        
        // 添加调试信息
        console.log('筛选参数:', params);
        console.log('当前筛选状态:', filters.status);
      }

      console.log('API对象:', api);
      console.log('调用方法: annotatorTasks');
      console.log('参数:', params);
      
      const response = await api.callApi('annotatorTasks', { 
        params,
        signal: abortController.signal 
      });
      
      // 检查组件是否仍然挂载
      if (!isMounted) {
        console.log('组件已卸载，取消处理响应');
        return;
      }
      
      console.log('API响应:', response); // 调试日志
      console.log('响应类型:', typeof response);
      console.log('响应是否为数组:', Array.isArray(response));
      
      // 处理不同的响应格式
      let taskList = [];
      
      console.log('原始任务数据:', taskList); // 调试日志
      if (response && response.tasks) {
        // 我们的新API格式：{tasks: [...], total: N}
        taskList = response.tasks;
      } else if (response && response.results) {
        // 分页响应格式
        taskList = response.results;
      } else if (Array.isArray(response)) {
        // 直接返回任务数组
        taskList = response;
      }
      
              if (taskList && taskList.length > 0) {
          // 处理任务数据，确保有正确的显示字段
          const processedTasks = await Promise.all(taskList.map(async task => {
          // 从task.data中提取标题和描述
          let title = '未命名任务';
          let description = '';
          
          if (task.data) {
            // 优先使用title或text字段
            if (task.data.title) {
              title = task.data.title;
            } else if (task.data.text) {
              title = task.data.text;
            } else if (task.data.image) {
              // 如果有图片，使用图片路径作为标题
              title = '图片任务: ' + task.data.image.split('/').pop();
            } else if (task.data.file) {
              // 如果有文件，使用文件名作为标题
              title = '文件任务: ' + task.data.file.split('/').pop();
            }
            
            // 设置描述
            description = task.data.text || task.data.description || task.data.image || task.data.file || '';
          }
          
          // 获取项目名称 - 需要从项目ID获取项目信息
          let projectName = '未知项目';
          let projectId = null;
          
                      // 调试信息
            console.log('=== 任务项目信息调试 ===');
            console.log('任务ID:', task.id);
            console.log('task.project:', task.project);
            console.log('task.project_id:', task.project_id);
            console.log('task.project类型:', typeof task.project);
            console.log('task.project_title:', task.project_title);
            console.log('task.project_name:', task.project_name);
            console.log('完整任务对象:', task);
            console.log('========================');
          
                      // 尝试多种方式获取项目信息
            console.log('开始处理项目信息...');
            
            if (task.project && typeof task.project === 'object' && task.project.title) {
              // 如果project是对象且有title
              projectName = task.project.title;
              projectId = task.project.id;
              console.log('✅ 使用project对象:', { title: projectName, id: projectId });
            } else if (task.project && typeof task.project === 'number') {
            // 如果project是数字ID，尝试获取项目名称
            projectId = task.project;
            
                          console.log('🔍 处理数字项目ID:', projectId);
              
              // 检查是否有其他方式获取项目名称
              if (task.project_title) {
                projectName = task.project_title;
                console.log('✅ 使用task.project_title:', projectName);
              } else if (task.project_name) {
                projectName = task.project_name;
                console.log('✅ 使用task.project_name:', projectName);
              } else if (task.project && task.project.title) {
                projectName = task.project.title;
                console.log('✅ 使用task.project.title:', projectName);
              } else {
                console.log('📡 通过API获取项目名称...');
                // 尝试通过API获取项目名称
                projectName = await getProjectName(projectId);
              }
              
              console.log('✅ 最终项目名称:', { projectId, projectName });
                      } else if (task.project_id) {
              // 如果task.project_id存在
              projectId = task.project_id;
              console.log('🔍 处理task.project_id:', projectId);
              
              // 检查是否有其他方式获取项目名称
              if (task.project_title) {
                projectName = task.project_title;
                console.log('✅ 使用task.project_title:', projectName);
              } else if (task.project_name) {
                projectName = task.project_name;
                console.log('✅ 使用task.project_name:', projectName);
              } else {
                console.log('📡 通过API获取项目名称...');
                // 尝试通过API获取项目名称
                projectName = await getProjectName(projectId);
              }
              
              console.log('✅ 最终项目名称:', { projectId, projectName });
                      } else if (task.project && typeof task.project === 'string') {
              // 如果project是字符串（可能是项目名称）
              projectName = task.project;
              projectId = null;
              console.log('✅ 使用project字符串:', { projectName });
                      } else if (task.project && task.project !== null) {
              // 如果project存在但不是null，尝试转换为数字
              console.log('🔍 尝试转换project为数字:', task.project);
              const projectNum = parseInt(task.project);
              if (!isNaN(projectNum)) {
                projectId = projectNum;
                console.log('✅ 成功转换为数字:', projectId);
                
                // 检查是否有其他方式获取项目名称
                if (task.project_title) {
                  projectName = task.project_title;
                  console.log('✅ 使用task.project_title:', projectName);
                } else if (task.project_name) {
                  projectName = task.project_name;
                  console.log('✅ 使用task.project_name:', projectName);
                } else {
                  console.log('📡 通过API获取项目名称...');
                  // 尝试通过API获取项目名称
                  projectName = await getProjectName(projectId);
                }
                
                console.log('✅ 最终项目名称:', { projectId, projectName });
              } else {
                console.log('❌ project无法转换为数字:', task.project);
              }
            } else {
              console.log('❌ 无法确定项目信息，使用默认值');
            }
          
          // 获取任务状态 - 支持更多状态值
          let status = 'unknown';
          
          // 检查多种可能的状态字段
          if (task.is_labeled !== undefined) {
            status = task.is_labeled ? 'completed' : 'pending';
          } else if (task.status) {
            // 如果task.status存在，直接使用
            status = task.status;
          } else if (task.annotation_status) {
            // 检查annotation_status字段
            status = task.annotation_status;
          } else if (task.completed_at) {
            // 如果有完成时间，认为是已完成
            status = 'completed';
          }
          
          // 标准化状态值，确保与筛选器匹配
          if (status === 'labeled' || status === 'done' || status === 'true') {
            status = 'completed';
          } else if (status === 'unlabeled' || status === 'new' || status === 'false') {
            status = 'pending';
          } else if (status === 'in_progress' || status === 'progress') {
            status = 'in_progress';
          }
          
          // 添加状态调试信息
          console.log('任务状态处理:', {
            taskId: task.id,
            originalStatus: task.is_labeled,
            processedStatus: status
          });
          
          return {
            ...task,
            title: title,
            description: description,
            project_name: projectName,
            project_id: projectId,
            status: status
          };
        }));
        console.log('处理后的任务:', processedTasks); // 调试日志
        
        // 检查组件是否仍然挂载
        if (isMounted) {
          setTasks(processedTasks);
        } else {
          console.log('组件已卸载，不更新状态');
        }
      } else {
        console.log('没有找到任务数据'); // 调试日志
        // 检查组件是否仍然挂载
        if (isMounted) {
          setTasks([]);
        } else {
          console.log('组件已卸载，不更新状态');
        }
      }
      
    } catch (err) {
      // 检查组件是否仍然挂载
      if (!isMounted) {
        console.log('组件已卸载，不处理错误');
        return;
      }
      
      console.error('Error fetching tasks:', err);
      const errorMessage = err.message || '未知错误';
      setError('获取任务数据失败: ' + errorMessage);
      setTasks([]);
    } finally {
      // 检查组件是否仍然挂载
      if (isMounted) {
        setLoading(false);
      } else {
        console.log('组件已卸载，不更新loading状态');
      }
    }
    
    // 返回清理函数
    return () => {
      console.log('清理fetchTasks请求');
      abortController.abort();
    };
  }, [api, filters.status, isMounted]);

  // 组件挂载状态管理
  useEffect(() => {
    setIsMounted(true);
    
    return () => {
      setIsMounted(false);
    };
  }, []);

  // 初始加载
  useEffect(() => {
    if (isMounted) {
      const cleanup = fetchTasks();
      return cleanup;
    }
  }, [isMounted, fetchTasks]);
  
  // 当筛选条件改变时重新获取数据
  useEffect(() => {
    if (isMounted) {
      const cleanup = fetchTasks();
      return cleanup;
    }
  }, [filters.status, isMounted, fetchTasks]);

  // 过滤任务（本地搜索过滤）
  const filteredTasks = tasks.filter(function(task) {
    if (!filters.search) return true;
    
    const searchTerm = filters.search.toLowerCase();
    const title = task.title || '';
    const description = task.description || '';
    const projectName = task.project_name || '';
    
    return (
      title.toLowerCase().indexOf(searchTerm) !== -1 ||
      description.toLowerCase().indexOf(searchTerm) !== -1 ||
      projectName.toLowerCase().indexOf(searchTerm) !== -1
    );
  });

  // 更新筛选条件
  const updateFilters = useCallback(function(newFilters) {
    setFilters(function(prev) {
      const updated = Object.assign({}, prev);
      if (newFilters.status !== undefined) {
        updated.status = newFilters.status;
      }
      if (newFilters.search !== undefined) {
        updated.search = newFilters.search;
      }
      return updated;
    });
  }, []);

  // 处理任务点击
  const handleTaskClick = useCallback(function(task) {
    // 检查组件是否仍然挂载
    if (!isMounted) {
      console.log('组件已卸载，不处理任务点击');
      return;
    }
    
    console.log('Task clicked:', task);
    
    try {
      // 使用真实的项目ID
      let projectId = null;
      
      // 优先使用我们处理后的project_id
      if (task.project_id) {
        projectId = task.project_id;
      } else if (task.project && typeof task.project === 'number') {
        // 如果project是数字ID
        projectId = task.project;
      } else if (task.project && typeof task.project === 'object' && task.project.id) {
        // 如果project是对象且有id
        projectId = task.project.id;
      }
      
      if (!projectId) {
        console.error('Task has no project ID:', task);
        alert('任务缺少项目信息，无法跳转');
        return;
      }
      
      // 跳转到项目的数据管理页面
      history.push('/projects/' + projectId + '/data');
      console.log('正在跳转到项目 ' + projectId + ' 的数据管理页面...');
      
    } catch (err) {
      console.error('Error navigating to task:', err);
      const errorMessage = err.message || '未知错误';
      alert('跳转失败: ' + errorMessage);
    }
  }, [history, isMounted]);

  // 刷新数据
  const refreshTasks = useCallback(function() {
    fetchTasks();
  }, [fetchTasks]);

  return {
    tasks: filteredTasks,
    loading,
    error,
    filters,
    updateFilters,
    handleTaskClick,
    refreshTasks
  };
};
