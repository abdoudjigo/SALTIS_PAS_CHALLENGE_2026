// Fonds de carte (fichiers statiques du front) : contours des départements et des zones.
import { useQuery } from '@tanstack/react-query'
import { lireGeo, type Contours, type ContoursZones } from './geo'

// `actif` à faux : rien n'est téléchargé (accueil sans globe : connexion lente, pas de WebGL, pas de jeton Mapbox)
export const useContours = (actif = true) =>
  useQuery({ queryKey: ['geo-departements'], queryFn: () => lireGeo<Contours>('/geo/departements.geojson'), staleTime: Infinity, gcTime: Infinity, enabled: actif })

export const useContoursZones = (actif = true) =>
  useQuery({ queryKey: ['geo-zones'], queryFn: () => lireGeo<ContoursZones>('/geo/zones_agroecologiques.geojson'), staleTime: Infinity, gcTime: Infinity, enabled: actif })
