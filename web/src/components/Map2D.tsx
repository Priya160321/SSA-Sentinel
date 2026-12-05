import { MapContainer, TileLayer, Marker, Popup } from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import L from 'leaflet';
import markerIcon2x from 'leaflet/dist/images/marker-icon-2x.png';
import markerIcon from 'leaflet/dist/images/marker-icon.png';
import markerShadow from 'leaflet/dist/images/marker-shadow.png';

// Leaflet's default marker icon path resolution breaks under Vite bundling;
// this is the standard fix (re-point to the bundled asset URLs).
const defaultIcon = L.icon({
  iconUrl: markerIcon,
  iconRetinaUrl: markerIcon2x,
  shadowUrl: markerShadow,
  iconSize: [25, 41],
  iconAnchor: [12, 41],
});

interface Props {
  satelliteName: string;
  latitudeDeg: number;
  longitudeDeg: number;
}

export function Map2D({ satelliteName, latitudeDeg, longitudeDeg }: Props) {
  return (
    <MapContainer
      center={[latitudeDeg, longitudeDeg]}
      zoom={2}
      scrollWheelZoom={false}
      className="h-80 w-full rounded-lg"
    >
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <Marker position={[latitudeDeg, longitudeDeg]} icon={defaultIcon}>
        <Popup>
          {satelliteName}
          <br />
          {latitudeDeg.toFixed(3)}°, {longitudeDeg.toFixed(3)}°
        </Popup>
      </Marker>
    </MapContainer>
  );
}
