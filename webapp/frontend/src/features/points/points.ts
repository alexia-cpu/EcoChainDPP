import type { MaterialCategory } from '../../api/endpoints'

export interface RecyclingPoint {
  id: string
  name: string
  address: string
  lat: number
  lng: number
  types: MaterialCategory[]
}

const ALL_TYPES: MaterialCategory[] = ['plastic', 'glass', 'cardboard', 'metal', 'battery', 'clothes']

// The EcoChain API has no endpoint to list recycling points with coordinates yet, so the list is static.
// Source: Ajuntament de Barcelona, "Punts verds de la ciutat de Barcelona" (Punts Verds de Zona),
// https://opendata-ajuntament.barcelona.cat/data/dataset/punts-verds — CC BY 4.0, updated 2025-09-23.
// The dataset does not list accepted materials; deixalleries take every category we classify.
// Les Corts-Pedralbes keeps the id of the demo point in frontend/mock/examples.yaml.
export const RECYCLING_POINTS: RecyclingPoint[] = [
  { id: '731721ef-ec73-4ade-b48d-74f8afa4a6af', name: 'Punt Verd Les Corts-Pedralbes', address: "Av. d'Esplugues, 58-60, 08034 Barcelona", lat: 41.38888, lng: 2.10826, types: ALL_TYPES },
  { id: 'pv_collserola', name: 'Punt Verd Collserola', address: 'C. de Collserola, 2, 08035 Barcelona', lat: 41.41627, lng: 2.1362, types: ALL_TYPES },
  { id: 'pv_vall_hebron', name: "Punt Verd Vall d'Hebron", address: 'C. de Jorge Manrique, 2, 08035 Barcelona', lat: 41.43144, lng: 2.15334, types: ALL_TYPES },
  { id: 'pv_montjuic', name: 'Punt Verd Montjuïc', address: 'C. dels Motors, 84, 08040 Barcelona', lat: 41.34856, lng: 2.13876, types: ALL_TYPES },
  { id: 'pv_forum', name: 'Punt Verd Fòrum', address: 'Av. del Litoral, 115, 08005 Barcelona', lat: 41.40847, lng: 2.22225, types: ALL_TYPES },
  { id: 'pv_sant_andreu', name: 'Punt Verd Sant Andreu', address: 'C. de Caracas, 46, 08030 Barcelona', lat: 41.44555, lng: 2.20236, types: ALL_TYPES },
  { id: 'pv_vallbona', name: 'Punt Verd Vallbona', address: 'C. de Castelladral, 6-10, 08033 Barcelona', lat: 41.46502, lng: 2.18603, types: ALL_TYPES },
]
