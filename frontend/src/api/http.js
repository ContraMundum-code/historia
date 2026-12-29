import axios from 'axios'

/** A single transport shared by every API module. */
export const http = axios.create({
  baseURL: import.meta.env?.VITE_API_BASE_URL || '/api/v1',
  timeout: 15000,
})

export class ApiError extends Error {
  constructor(message, { status = null, code = null, data = null, cause } = {}) {
    super(message, { cause })
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.data = data
  }
}

// Return the backend JSON itself: arrays remain arrays; paginated results keep items/total.
http.interceptors.response.use(
  response => response.data,
  error => {
    if (axios.isCancel(error)) return Promise.reject(error)
    const status = error.response?.status ?? null
    const data = error.response?.data ?? null
    const message = typeof data?.message === 'string' ? data.message : typeof data?.error === 'string' ? data.error
      : error.code === 'ECONNABORTED' ? '请求超时，请重试'
      : status ? `接口请求失败（${status}）` : '无法连接后端，请检查服务是否启动'
    return Promise.reject(new ApiError(message, { status, code: error.code, data, cause: error }))
  },
)

/** Omit blank filters, but keep valid zero years and other numeric values. */
export function get(path, params = {}, options = {}) {
  const filtered = Object.fromEntries(Object.entries(params).filter(([, value]) =>
    value !== undefined && value !== null && value !== '',
  ))
  return http.get(path, { ...options, params: filtered })
}

export function idPath(id) {
  if (!Number.isSafeInteger(Number(id)) || Number(id) <= 0) {
    throw new TypeError('ID 必须是正整数')
  }
  return String(Number(id))
}
