import axios from 'axios'

/** 后续所有后端请求都走这个实例 */
const api = axios.create({
  baseURL: 'http://localhost:8003',
  timeout: 30000,
})

export default api
