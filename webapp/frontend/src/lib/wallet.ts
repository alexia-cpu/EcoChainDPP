// Same pattern as EthAddress in api/openapi.yaml.
export function isEthAddress(value: string): boolean {
  return /^0x[0-9a-fA-F]{40}$/.test(value)
}
