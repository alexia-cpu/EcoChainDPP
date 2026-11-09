// Merges demo examples into a copy of the PT2 contract so Prism returns realistic data.
// The contract itself (pt2-dpp-api/api/openapi.yaml) is never modified.
import path from 'node:path'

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

/**
 * Re-expresses every external `$ref` (one not starting with `#`) so it still points at the same
 * file when the document is written to another folder.
 * @param {object} spec Parsed OpenAPI document.
 * @param {string} fromDir Folder the document's refs are relative to.
 * @param {string} toDir Folder the rewritten document will be written to.
 * @returns {object} A new document; `spec` is not modified.
 */
export function rebaseRefs(spec, fromDir, toDir) {
  const walk = (node) => {
    if (Array.isArray(node)) return node.map(walk)
    if (!node || typeof node !== 'object') return node
    const out = {}
    for (const [key, value] of Object.entries(node)) {
      if (key === '$ref' && typeof value === 'string' && !value.startsWith('#')) {
        const [file, fragment] = value.split('#')
        const rebased = path.posix.relative(toDir, path.posix.resolve(fromDir, file))
        out[key] = fragment === undefined ? rebased : `${rebased}#${fragment}`
      } else {
        out[key] = walk(value)
      }
    }
    return out
  }
  return walk(spec)
}
