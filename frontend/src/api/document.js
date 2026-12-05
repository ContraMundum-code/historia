import { get, idPath } from './http.js'

/** params: q, book, dynasty_id, page, per_page. Upload is not implemented in PR #7. */
export const getDocuments = (params = {}, options = {}) => get('/documents', params, options)
export const getDocument = (id, options = {}) => get(`/documents/${idPath(id)}`, {}, options)
