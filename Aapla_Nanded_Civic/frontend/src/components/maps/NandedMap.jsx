import {useUiText} from '../../i18n/language';
import {post} from '../../services/api';
import React from 'react';
import { MapContainer, TileLayer, Marker, Popup, useMap, useMapEvents } from 'react-leaflet';
import L from 'leaflet';
import { NANDED_CENTER } from '../../data/mockData';

function getMarkerColor(grievance) {
  if (grievance.status === 'Citizen Resolved') return '#10B981';
  if (grievance.status === 'In Progress' || grievance.status === 'Work Completed') return '#0EA5E9';
  if (grievance.priority === 'Critical') return '#E11D48';
  if (grievance.priority === 'High') return '#F97316';
  return '#D97706';
}

function createPinIcon(color, isSelected = false) {
  const size = isSelected ? 22 : 16;
  return L.divIcon({
    className: 'custom-div-icon',
    html: `<div style="
      width:${size}px;
      height:${size}px;
      border-radius:9999px;
      background:${color};
      border:3px solid #FFFFFF;
      box-shadow:0 2px 6px rgba(15,23,42,0.45);
    "></div>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2]
  });
}

function FollowLocations({ locations, focus }) {
  const map = useMap();
  React.useEffect(() => {
    const points = JSON.parse(locations);
    if (points.length) map.fitBounds(points, { padding: [28, 28], maxZoom: focus ? 17 : 14, animate:false });
  }, [locations, map, focus]);
  return null;
}

function hotspotIcon(color, votes) {
  const size = Math.min(155, 64 + 17 * Math.sqrt(votes));
  return L.divIcon({
    className: 'civic-heat-spot',
    html: '<div style="width:100%;height:100%;border-radius:50%;background:radial-gradient(circle,' +
      color + '99 0%,' + color + '45 40%,' + color + '00 72%)"></div>',
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
  });
}

function CenterSite({point}) {
  const map=useMap();
  React.useEffect(()=>{
    if(point)map.setView([point.lat,point.lng],point.zoom||16,{animate:false});
  },[map,point]);
  return null;
}

function LocationPickerHandler({ onPickLocation }) {
  useMapEvents({
    click(e) {
      if (onPickLocation) {
        onPickLocation({ lat: Number(e.latlng.lat.toFixed(5)), lng: Number(e.latlng.lng.toFixed(5)) });
      }
    }
  });
  return null;
}

export default function NandedMap({
  grievances = [],
  height = '380px',
  interactivePick = false,
  pickedLocation = null,
  onPickLocation = null,
  showHotspots = false,
  includeResolvedHotspots = false,
  publicMode = false,
  focus = null,
  onSelectGrievance = null
}) {
  const [tilesUnavailable,setTilesUnavailable]=React.useState(false);
  const translate=useUiText();
  const [viewport,setViewport]=React.useState(null);
  const [query,setQuery]=React.useState(pickedLocation?.address||'');
  const [results,setResults]=React.useState([]);
  const [searchPoint,setSearchPoint]=React.useState(null);
  const [busy,setBusy]=React.useState(false);
  const [error,setError]=React.useState('');
  const marker=interactivePick?pickedLocation:searchPoint;
  React.useEffect(()=>{setSearchPoint(null)},[focus]);
  React.useEffect(()=>{if(pickedLocation?.address&&!query)setQuery(pickedLocation.address)},[pickedLocation]);
  const [typing,setTyping]=React.useState(false);
  React.useEffect(()=>{
    if(!typing||busy||query.trim().length<3)return;
    let active=true;
    const timer=setTimeout(async()=>{
      try{
        const {items}=await post('/extensions/areas?local_only=true',{query:query.trim()});
        if(!active)return;
        if(items.length===1)choose(items[0],true);
        else if(items.length)setResults(items);
      }catch{/* Explicit search still reports network errors. */}
    },450);
    return ()=>{active=false;clearTimeout(timer)};
  },[query,typing,busy]);
  function choose(point,keepText=false){
    setTyping(false);
    setViewport(null);setResults([]);setError('');if(!keepText)setQuery(point.address);
    if(interactivePick)onPickLocation(point);
    else setSearchPoint(point);
  }
  async function search(){
    if(busy||query.trim().length<2)return;
    setTyping(false);setBusy(true);setError('');setResults([]);
    try{
      const {items,viewport:area}=await post('/extensions/areas',{query:query.trim()});
      if(items.length===1&&!items[0].suggestion)choose(items[0]);
      else if(items.length)setResults(items);
      else {
        if(area)setViewport({...area,zoom:13});
        setError('No exact match. Try a nearby landmark or place a pin.');
      }
    }catch(e){setError(e.message)}
    finally{setBusy(false)}
  }
  const visibleGrievances = grievances.filter(g=>!g.isSensitive && Number.isFinite(g.lat) && Number.isFinite(g.lng));
  const hotspotLocations = includeResolvedHotspots ? visibleGrievances : visibleGrievances.filter(g => g.status !== 'Citizen Resolved');
  const locations = JSON.stringify(visibleGrievances.map(g => [g.lat, g.lng]));
  const tileUrl=import.meta.env.VITE_MAP_TILE_URL||(import.meta.env.DEV?"https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png":"/tiles/{z}/{x}/{y}.png");

  return (
    <div className="rounded-xl overflow-hidden border border-slate-200 bg-white shadow-sm">
      {tilesUnavailable && <div className="text-xs text-amber-800 bg-amber-50 px-3 py-2">Map tiles unavailable. Check the map tile service; coordinates and available case markers remain usable.</div>}
      <div style={{ height }} className="w-full relative">
        <MapContainer
          center={pickedLocation ? [pickedLocation.lat, pickedLocation.lng] : NANDED_CENTER}
          zoom={13}
          minZoom={5} maxZoom={19} maxBounds={[[5,66],[39,100]]} maxBoundsViscosity={1}
          scrollWheelZoom={true}
          style={{ height: '100%', width: '100%' }}
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url={tileUrl} eventHandlers={{tileerror:()=>setTilesUnavailable(true),tileload:()=>setTilesUnavailable(false)}}
          />

          {!interactivePick && <FollowLocations locations={locations} focus={focus} />}
          {(interactivePick||(!publicMode&&viewport)) && <LocationPickerHandler onPickLocation={point=>choose({...point,address:query.trim()})} />}
          <CenterSite point={marker||viewport}/>

          {marker && (
            <Marker
              position={[marker.lat, marker.lng]}
              icon={createPinIcon('#0F766E', true)}
            >
              <Popup>
                <div className="text-xs font-medium text-slate-800">
                  {marker.address || "Selected Complaint Location"}
                  <div className="font-mono text-[11px] text-slate-500 mt-0.5">
                    {marker.lat}, {marker.lng}
                  </div>
                </div>
              </Popup>
            </Marker>
          )}

          {showHotspots && hotspotLocations.map(g => (
            <Marker key={'heat-' + g.id} position={[g.lat, g.lng]} interactive={false} keyboard={false}
              icon={hotspotIcon(getMarkerColor(g), g.linkedCount || 1)} zIndexOffset={-10000} />
          ))}
          {visibleGrievances.map((g) => {
            const color = getMarkerColor(g);
            return (
              <React.Fragment key={g.id}>
                <Marker position={[g.lat, g.lng]} icon={createPinIcon(color)}>
                  <Popup>
                    <div className="min-w-[200px] text-xs space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-slate-900">{g.id}</span>
                        <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 font-medium">
                          {g.status}
                        </span>
                      </div>
                      <p className="font-semibold text-slate-900 leading-snug">{g.title}</p>
                      <p className="text-slate-600">{g.department}</p>
                      <p className="text-slate-500">{g.ward}</p>
                      {g.linkedCount > 1 && (
                        <p className="text-teal-700 font-medium">
                          {g.linkedCount} grouped reports ({g.incidentId})
                        </p>
                      )}
                      {onSelectGrievance && (
                        <button
                          onClick={() => onSelectGrievance(g)}
                          className="mt-1.5 w-full py-1 px-2 bg-slate-900 text-white rounded text-xs font-medium hover:bg-slate-800"
                        >
                          Inspect Case
                        </button>
                      )}
                    </div>
                  </Popup>
                </Marker>
              </React.Fragment>
            );
          })}
        </MapContainer>
      </div>
      {(interactivePick||!publicMode)&&<div className="p-3 space-y-2 border-t text-xs">
        <label className="block font-semibold">
          Area or landmark
          <input value={query} disabled={busy} maxLength={120} placeholder="SGGS College, Nanded"
            className="mt-1 block w-full rounded-lg border p-2 text-sm font-normal"
            onChange={e=>{setTyping(true);setViewport(null);setQuery(e.target.value);setResults([]);setError('');if(interactivePick&&pickedLocation)onPickLocation(null);else setSearchPoint(null)}}
            onKeyDown={e=>{if(e.key==='Enter'){e.preventDefault();search()}}}/>
        </label>
        <button type="button" className="bg-teal-800 text-white rounded-lg px-3 py-2 disabled:opacity-50" disabled={busy||query.trim().length<2} onClick={search}>Search map</button>
        <p className="text-slate-600">Nanded places are matched locally. Search map may send the place name to OpenStreetMap.</p>
        {error&&<p role="status">{translate(error)}</p>}
        {results.map((p,i)=><button type="button" key={i} className="block text-left underline text-teal-800" onClick={()=>choose(p)}>{p.address}</button>)}
        {marker&&<p>{marker.address} · {marker.lat}, {marker.lng}</p>}
      </div>}
      <div className="px-3 py-2 bg-slate-50 border-t border-slate-200 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-600">
        <div className="flex flex-wrap items-center gap-3">
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-rose-600"></span> Critical
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-orange-500"></span> High
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-amber-500"></span> Medium
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-sky-500"></span> In Progress / Proof
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-emerald-500"></span> Resolved
          </span>
        </div>
        {showHotspots && !hotspotLocations.length && <span>{publicMode ? 'No public hotspots yet' : includeResolvedHotspots ? 'No cases with visible locations' : 'No open cases with visible locations'}</span>}
        <span className="font-mono text-slate-500">Nanded GIS · OpenStreetMap</span>
      </div>
    </div>
  );
}
