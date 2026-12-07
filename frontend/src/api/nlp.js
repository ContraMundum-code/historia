import {http} from './http.js'
// PR #7 exposes this synchronous endpoint, but its extraction functions are placeholders.
export const extractText = (text, tasks = ['ner','relation','event'], options = {}) =>
  http.post('/nlp/extract', {text,tasks}, {timeout:120000,...options})

export const reviewExtraction = (payload, options = {}) =>
  http.post('/nlp/review', payload, options)
