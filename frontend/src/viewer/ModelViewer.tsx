import { Suspense, useState } from 'react'
import { Canvas } from '@react-three/fiber'
import { Bounds, Center, ContactShadows, Environment, OrbitControls, useGLTF } from '@react-three/drei'
import { FiBox, FiMaximize2, FiRotateCcw } from 'react-icons/fi'
import { Button } from '../components/ui/Button'

function Model({ url, wireframe }: { url: string; wireframe: boolean }) {
  const gltf = useGLTF(url)
  gltf.scene.traverse((child) => {
    if ('material' in child && child.material) {
      const materials = Array.isArray(child.material) ? child.material : [child.material]
      materials.forEach((material) => {
        if ('wireframe' in material) material.wireframe = wireframe
      })
    }
  })
  return <primitive object={gltf.scene} />
}

export default function ModelViewer({ url }: { url?: string }) {
  const [wireframe, setWireframe] = useState(false)
  const [autoRotate, setAutoRotate] = useState(false)
  const [resetKey, setResetKey] = useState(0)
  const [fullscreen, setFullscreen] = useState(false)

  return (
    <section className={fullscreen
      ? 'fixed inset-3 z-50 flex flex-col overflow-hidden rounded-2xl border border-white/10 bg-slate-950 shadow-2xl'
      : 'overflow-hidden rounded-2xl border border-white/10 bg-slate-950 shadow-sm'}>
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 bg-slate-950 px-4 py-3 sm:px-5">
        <div className="flex items-center gap-3">
          <span className="grid h-9 w-9 place-items-center rounded-xl bg-indigo-400/15 text-indigo-300"><FiBox className="h-4 w-4" /></span>
          <div>
            <h2 className="text-sm font-semibold text-white">3D model</h2>
            <p className="text-xs text-slate-400">Drag to orbit · Scroll to zoom</p>
          </div>
        </div>
        <div className="flex items-center gap-1 rounded-xl border border-white/10 bg-white/5 p-1">
          <Button size="sm" variant={wireframe ? 'secondary' : 'ghost'} className="text-slate-200 hover:text-white" onClick={() => setWireframe((value) => !value)} aria-pressed={wireframe}>
            {wireframe ? 'Solid view' : 'Wireframe'}
          </Button>
          <Button size="sm" variant={autoRotate ? 'secondary' : 'ghost'} className="text-slate-200 hover:text-white" onClick={() => setAutoRotate((value) => !value)} aria-pressed={autoRotate}>
            {autoRotate ? 'Stop spin' : 'Auto rotate'}
          </Button>
          <Button size="icon" variant="ghost" className="text-slate-300 hover:text-white" onClick={() => setResetKey((value) => value + 1)} aria-label="Reset camera" title="Reset camera"><FiRotateCcw /></Button>
          <Button size="icon" variant="ghost" className="text-slate-300 hover:text-white" onClick={() => setFullscreen((value) => !value)} aria-label={fullscreen ? 'Exit fullscreen' : 'Fullscreen'} title={fullscreen ? 'Exit fullscreen' : 'Fullscreen'}><FiMaximize2 /></Button>
        </div>
      </div>

      <div className={fullscreen ? 'relative min-h-0 flex-1' : 'relative h-[min(68vh,680px)] min-h-[420px]'}>
        <Canvas camera={{ position: [4, 2.8, 5], fov: 38 }} dpr={[1, 1.75]} shadows gl={{ antialias: true }}>
          <color attach="background" args={['#000000']} />
          <ambientLight intensity={0.7} />
          <hemisphereLight args={['#ffffff', '#aab6c7', 1.15]} />
          <directionalLight position={[5, 8, 5]} intensity={2.3} castShadow shadow-mapSize={[2048, 2048]} />
          <directionalLight position={[-5, 3, -4]} intensity={0.85} color="#c7d2fe" />
          <Suspense fallback={null}>
            {url
              ? <Bounds key={url} fit clip observe margin={1.25}><Center><Model url={url} wireframe={wireframe} /></Center></Bounds>
              : null}
            <Environment preset="studio" />
            <ContactShadows position={[0, -0.9, 0]} opacity={0.28} scale={8} blur={2.8} far={4} />
          </Suspense>
          <gridHelper args={[10, 20, '#b9c4d2', '#d8dfe8']} position={[0, -0.92, 0]} />
          <OrbitControls key={resetKey} makeDefault enableDamping dampingFactor={0.08} autoRotate={autoRotate} autoRotateSpeed={1.2} minDistance={0.5} maxDistance={100} />
        </Canvas>
        <div className="pointer-events-none absolute bottom-4 left-4 rounded-lg border border-white/15 bg-black/65 px-3 py-2 text-xs text-white/80 shadow-sm backdrop-blur">
          Left drag: orbit <span className="mx-1 text-white/35">·</span> Right drag: pan <span className="mx-1 text-white/35">·</span> Scroll: zoom
        </div>
      </div>
      {!url && <p className="border-t border-white/10 px-5 py-3 text-xs text-slate-400">A generated mesh will appear here when the project report includes a mesh URL.</p>}
    </section>
  )
}
