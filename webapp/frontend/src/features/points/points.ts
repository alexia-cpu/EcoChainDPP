import type { MaterialCategory } from '../../api/endpoints'

export interface RecyclingPoint {
  id: string
  name: string
  address: string
  lat: number
  lng: number
  types: MaterialCategory[]
}

// Mock data: the EcoChain API has no endpoint to list recycling points with coordinates yet.
// "Punt Verd Les Corts" uses the same id as the demo point in frontend/mock/examples.yaml.
export const RECYCLING_POINTS: RecyclingPoint[] = [
  { id: 'rp_01', name: 'Campus Nord recycling corner', address: 'C. de Jordi Girona, 1-3, 08034 Barcelona', lat: 41.3895, lng: 2.1135, types: ['plastic', 'cardboard', 'glass'] },
  { id: 'rp_02', name: 'Containers Pl. de Pius XII', address: 'Av. Diagonal, 640, 08017 Barcelona', lat: 41.3877, lng: 2.1178, types: ['plastic', 'cardboard'] },
  { id: 'rp_03', name: 'Containers Zona Universitària', address: 'Av. Diagonal, 690, 08034 Barcelona', lat: 41.3849, lng: 2.111, types: ['glass', 'metal'] },
  { id: 'rp_04', name: 'Containers Av. de Pedralbes', address: 'Av. de Pedralbes, 61, 08034 Barcelona', lat: 41.3935, lng: 2.116, types: ['plastic', 'cardboard'] },
  { id: 'rp_05', name: 'Battery & e-waste drop-off', address: "C. de Sor Eulàlia d'Anzizu, 2, 08034 Barcelona", lat: 41.3921, lng: 2.1098, types: ['battery', 'metal'] },
  { id: 'rp_06', name: 'Textile bin C. del Capità Arenas', address: 'C. del Capità Arenas, 40, 08034 Barcelona', lat: 41.392, lng: 2.125, types: ['clothes', 'plastic', 'glass'] },
  { id: '731721ef-ec73-4ade-b48d-74f8afa4a6af', name: 'Punt Verd Les Corts', address: 'C. de Joan Güell, 220, 08028 Barcelona', lat: 41.3842, lng: 2.131, types: ['plastic', 'glass', 'cardboard', 'metal', 'battery', 'clothes'] },
]
