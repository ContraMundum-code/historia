import { get, idPath } from './http.js'

/** params: q, event_type, dynasty_id, year_from, year_to, page, per_page. No person_id filter yet. */
export const getEvents = (params = {}, options = {}) => get('/events', params, options)
export const getEvent = (id, options = {}) => get(`/events/${idPath(id)}`, {}, options)
