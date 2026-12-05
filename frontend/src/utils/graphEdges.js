// Group only for undirected visualization; retain original records for inspection.
export function mergeGraphEdges(edges = []) {
  const groups = new Map()
  for (const edge of edges) {
    const endpoints = [String(edge.source), String(edge.target)].sort()
    const key = JSON.stringify([...endpoints, edge.relation])
    if (!groups.has(key)) groups.set(key, { ...edge, records: [] })
    groups.get(key).records.push(edge)
  }
  return [...groups.values()].map(group => ({
    ...group,
    // Do not attribute one record's confidence to a group of differing records.
    confidence: group.records.every(r => r.confidence === group.confidence) ? group.confidence : null,
    recordCount: group.records.length,
  }))
}
