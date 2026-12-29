import { get } from './http.js'

export const getOverview = (options = {}) => get('/statistics/overview', {}, options)
export const getDynastyStatistics = (options = {}) => get('/statistics/dynasty', {}, options)
export const getCategoryStatistics = (options = {}) => get('/statistics/category', {}, options)
export const getRelationStatistics = (options = {}) => get('/statistics/relation', {}, options)
