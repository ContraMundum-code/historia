import { get } from './http.js'

/** params: person_id (optional), depth (1–3). No backend dynasty/type filters yet. */
export const getGraph = (params = {}, options = {}) => get('/graph', params, options)
