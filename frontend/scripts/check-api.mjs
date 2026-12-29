// Read-only integration check. Start Flask and Vite first; never imports/clears data.
import assert from 'node:assert/strict'
import { http, ApiError } from '../src/api/http.js'
import { getPersons, getPerson, getPersonRelations, getDynasties } from '../src/api/person.js'
import { getGraph } from '../src/api/graph.js'
import { getOverview, getDynastyStatistics, getCategoryStatistics, getRelationStatistics } from '../src/api/statistics.js'
import { getDocuments, getDocument } from '../src/api/document.js'
import { getEvents, getEvent } from '../src/api/event.js'

http.defaults.baseURL = process.env.API_TEST_BASE_URL || 'http://127.0.0.1:5173/api/v1'

try {
  const [overview, dynastyStats, categoryStats, relationStats, dynasties, people, docs, events] = await Promise.all([
    getOverview(), getDynastyStatistics(), getCategoryStatistics(), getRelationStatistics(),
    getDynasties(), getPersons({ name: '', birth_from: 0, page: 1, per_page: 5 }),
    getDocuments({ page: 1, per_page: 1 }), getEvents({ page: 1, per_page: 1 }),
  ])
  assert.ok(overview.persons > 0)
  assert.equal(people.items.length, 5)
  assert.equal(people.per_page, 5)
  for (const list of [dynastyStats, categoryStats, relationStats.types, relationStats.top_persons, dynasties]) {
    assert.ok(Array.isArray(list))
  }
  const search = await getPersons({ name: '苏轼' })
  const su = search.items.find(person => person.name === '苏轼')
  assert.ok(su, 'Name search should find Su Shi')
  const [person, relations, graph, doc, event] = await Promise.all([
    getPerson(su.person_id), getPersonRelations(su.person_id),
    getGraph({ person_id: su.person_id, depth: 1 }),
    getDocument(docs.items[0].document_id), getEvent(events.items[0].event_id),
  ])
  assert.equal(person.person_id, su.person_id)
  assert.ok(Array.isArray(person.events) && Array.isArray(person.categories))
  assert.equal(relations.relations.length, person.relations.length)
  assert.ok(graph.nodes.some(node => node.id === su.person_id))
  assert.equal(typeof doc.content, 'string')
  assert.ok(Array.isArray(event.participants))
  await assert.rejects(getPerson(2147483647), error =>
    error instanceof ApiError && error.status === 404 && error.data.error === 'person not found',
  )
  console.log(JSON.stringify({ result: 'passed', endpoints: 13, checked: ['JSON shapes', 'pagination', 'name search', 'zero-year filter', 'person relations', 'graph', 'document body', 'event participants', '404 ApiError'], overview }, null, 2))
} catch (error) {
  console.error(error.message)
  console.error('Start Flask (5000) and Vite (5173) first, or set API_TEST_BASE_URL.')
  process.exitCode = 1
}
