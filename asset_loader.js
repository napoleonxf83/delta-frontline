(() => {
  'use strict';

  async function findFirstExisting(paths) {
    for (const url of (paths || [])) {
      try {
        const res = await fetch(url, { method: 'HEAD' });
        if (res.ok) return url;
      } catch (e) {}
    }
    return null;
  }

  function normalizeModel(root, targetSize, axis = 'max', rotY = 0) {
    const wrapper = new THREE.Group();
    root.rotation.y += rotY;
    wrapper.add(root);
    const box = new THREE.Box3().setFromObject(root);
    const size = new THREE.Vector3(), center = new THREE.Vector3();
    box.getSize(size); box.getCenter(center);
    const refDim = axis === 'y' ? size.y : Math.max(size.x, size.y, size.z);
    if (refDim > 0.0001) {
      root.scale.multiplyScalar(targetSize / refDim);
      box.setFromObject(root); box.getCenter(center);
      root.position.x -= center.x;
      root.position.z -= center.z;
      root.position.y -= (axis === 'y' ? box.min.y : center.y);
    }
    root.traverse((obj) => {
      if (obj.isMesh) {
        obj.castShadow = true; obj.receiveShadow = true;
        if (obj.material) { obj.material.envMapIntensity = 1.25; obj.material.needsUpdate = true; }
      }
    });
    return wrapper;
  }

  async function initExternalAssets() {
    const eng = window.DELTA_ENGINE;
    if (!eng || typeof THREE === 'undefined') return;
    let cfg = null;
    try { const r = await fetch('./assets_config.json'); if (r.ok) cfg = await r.json(); } catch (e) { return; }
    if (!cfg) return;

    // 1. HDRI
    if (cfg.hdri && cfg.hdri.enabled && typeof THREE.RGBELoader === 'function') {
      if (await findFirstExisting([cfg.hdri.path])) {
        const pmrem = new THREE.PMREMGenerator(eng.renderer);
        pmrem.compileEquirectangularShader();
        new THREE.RGBELoader().setDataType(THREE.UnsignedByteType).load(cfg.hdri.path, (hdrTex) => {
          const envMap = pmrem.fromEquirectangular(hdrTex).texture;
          eng.scene.environment = envMap;
          if (cfg.hdri.setAsBackground) eng.scene.background = envMap;
          eng.renderer.toneMappingExposure = cfg.hdri.exposure || 1.1;
          hdrTex.dispose(); pmrem.dispose();
          console.log('[AssetLoader] HDRI 已加载:', cfg.hdri.path);
        });
      }
    }

    if (typeof THREE.GLTFLoader !== 'function') return;
    const gltfLoader = new THREE.GLTFLoader();
    if (typeof THREE.DRACOLoader === 'function') {
      const draco = new THREE.DRACOLoader();
      draco.setDecoderPath('https://www.gstatic.com/draco/versioned/decoders/1.5.6/');
      gltfLoader.setDRACOLoader(draco);
    }
    const loadModel = (url) => new Promise(res => gltfLoader.load(url, g => res(g), undefined, () => res(null)));

    // 2. Weapons
    for (const [idxStr, wCfg] of Object.entries(cfg.weapons || {})) {
      const idx = Number(idxStr);
      const url = await findFirstExisting(wCfg.paths);
      if (!eng.weaponMeshes[idx] || !url) continue;
      const gltf = await loadModel(url);
      if (!gltf) continue;
      const targetGroup = eng.weaponMeshes[idx];
      while (targetGroup.children.length) targetGroup.remove(targetGroup.children[0]);
      const model = normalizeModel(gltf.scene, wCfg.targetLength || 0.8, 'max', wCfg.rotY || 0);
      if (Array.isArray(wCfg.offset)) model.position.set(wCfg.offset[0], wCfg.offset[1], wCfg.offset[2]);
      targetGroup.add(model);
      console.log('[AssetLoader] 写实枪械已加载:', url);
    }

    // 3. Vehicles
    for (const kind of ['tank', 'ifv']) {
      const vCfg = cfg.vehicles && cfg.vehicles[kind];
      const url = vCfg && await findFirstExisting(vCfg.paths);
      if (!url) continue;
      const gltf = await loadModel(url);
      if (!gltf) continue;
      eng.vehicles.filter(v => v.kind === kind).forEach((v) => {
        const clone = normalizeModel(gltf.scene.clone(true), vCfg.targetLength || 7.2, 'max', vCfg.rotY || 0);
        v.group.children.forEach(ch => { if (ch !== v.hitMesh) ch.visible = false; });
        v.group.add(clone);
      });
      console.log('[AssetLoader] 写实载具已加载:', url);
    }

    // 4. Soldiers (with Mixamo Run skeletal animation!)
    for (const team of ['ally', 'enemy']) {
      const cCfg = cfg.characters && cfg.characters[team];
      const url = cCfg && await findFirstExisting(cCfg.paths);
      if (!url) continue;
      const gltf = await loadModel(url);
      if (!gltf) continue;
      eng.soldiers.filter(s => s.team === team).forEach((s) => {
        const cloneScene = gltf.scene.clone(true);
        const wrapped = normalizeModel(cloneScene, cCfg.targetHeight || 1.82, 'y', cCfg.rotY || 0);
        s.group.children.forEach(ch => { ch.visible = false; });
        s.group.add(wrapped);
        if (gltf.animations && gltf.animations.length > 0) {
          const mixer = new THREE.AnimationMixer(cloneScene);
          const clip = gltf.animations.find(a => /run|walk/i.test(a.name)) || gltf.animations[0];
          mixer.clipAction(clip).play();
          eng.registerMixer(mixer);
        }
      });
      console.log('[AssetLoader] 写实战士已加载:', url);
    }

      }

  window.addEventListener('load', () => { setTimeout(initExternalAssets, 350); });
})();
