// Merges demo examples into a copy of the PT2 contract so Prism returns realistic data.
// The contract itself (api/openapi.yaml) is never modified.

/**
 * @param {object} spec Parsed OpenAPI document.
 * @param {Record<string, Record<string, unknown>>} examples operationId -> status -> example value.
 * @returns {object} A new document with `examples.demo` set on each matching JSON response.
 */
export function applyExamples(spec, examples) {
  const out = structuredClone(spec)
  const operations = new Map()
  for (const pathItem of Object.values(out.paths ?? {})) {
    for (const op of Object.values(pathItem)) {
      if (op && typeof op === 'object' && op.operationId) operations.set(op.operationId, op)
    }
  }

  for (const [operationId, byStatus] of Object.entries(examples)) {
    const op = operations.get(operationId)
    if (!op) throw new Error(`Example for unknown operationId "${operationId}"`)
    for (const [status, value] of Object.entries(byStatus)) {
      const media = op.responses?.[status]?.content?.['application/json']
      if (!media) throw new Error(`No JSON response for ${operationId} ${status} in the spec`)
      media.examples = { demo: { value } }
    }
  }
  return out
}
