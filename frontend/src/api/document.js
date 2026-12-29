import { get, http, idPath } from './http.js'

export const getDocuments = (params = {}, options = {}) => get('/documents', params, options)
export const getDocument = (id, options = {}) => get(`/documents/${idPath(id)}`, {}, options)
export const previewDocument = (file, options = {}) => {
  const form = new FormData()
  form.append('file', file)
  return http.post('/documents/preview', form, {timeout:60000,...options})
}
export const createDocument = (payload, options = {}) => http.post('/documents', payload, options)
