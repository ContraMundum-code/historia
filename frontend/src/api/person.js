import { get, http, idPath } from './http.js'

/** params: name, dynasty_id, category, birth_from, birth_to, coverage, page, per_page */
export const getPersons = (params = {}, options = {}) => get('/persons', params, options)
export const getPerson = (id, options = {}) => get(`/persons/${idPath(id)}`, {}, options)
export const getPersonRelations = (id, options = {}) => get(`/persons/${idPath(id)}/relations`, {}, options)
export const getDynasties = (options = {}) => get('/dynasties', {}, options)
export const createDynasty = (payload, options = {}) => http.post('/dynasties', payload, options)
export const createPerson = (payload, options = {}) => http.post('/persons', payload, options)
