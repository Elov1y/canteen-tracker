(() => {
  const panel = document.querySelector("#campus-map");
  const map = panel.querySelector(".floor-map");
  const viewport = map.querySelector(".map-viewport");
  const stage = map.querySelector(".map-stage");
  const canvas = stage.querySelector("canvas");
  const progress = map.querySelector(".map-progress");
  const controls = map.querySelector(".map-zoom");
  const zoomIn = controls.querySelector('[data-zoom="in"]');
  const zoomOut = controls.querySelector('[data-zoom="out"]');
  const zoomReset = controls.querySelector('[data-zoom="reset"]');
  const pins = [...stage.querySelectorAll(".map-pin")];
  const key = map.querySelector(".map-key");
  const keyItems = [...key.querySelectorAll(".map-key-item")];
  const overlays = [...stage.querySelectorAll("[data-map-floor]")];
  const floors = [...map.querySelectorAll('input[name="map-floor"]')];
  const help = panel.querySelector("#map-help");
  const dialog = document.querySelector("#map-dialog");
  const expand = panel.querySelector("#expand-map");
  const close = panel.querySelector("#close-map");
  const context = canvas.getContext("2d");
  const plans = new Map();
  const pointers = new Map();
  const maxZoom = 4;
  let activePlan = null;
  let bounds = null;
  let loadId = 0;
  let view = { x: 0, y: 0, zoom: 1 };

  function drawPlan(plan) {
    const palette = getComputedStyle(map);
    const color = (property) => palette.getPropertyValue(property).trim();
    const density = 3;
    canvas.width = Math.ceil(bounds.width * density);
    canvas.height = Math.ceil(bounds.height * density);
    context.setTransform(density, 0, 0, density, -bounds.x * density, -bounds.y * density);
    context.strokeStyle = color("--map-edge");
    context.lineWidth = 0.85;
    context.lineJoin = "round";

    // Put corridors beneath rooms so adjoining edges remain easy to distinguish.
    for (const layer of ["corridor", "room"]) {
      for (const feature of plan.features) {
        if (feature.type !== layer) continue;
        const [[x, y], ...points] = feature.points;
        context.beginPath();
        context.moveTo(x, y);
        for (const [px, py] of points) context.lineTo(px, py);
        context.closePath();
        const fill = layer === "corridor" ? "--map-corridor" : "--map-room";
        context.fillStyle = color(fill);
        context.fill();
        context.stroke();
      }
    }
  }

  function fitBounds(plan) {
    const padding = 20;
    return { x: -padding, y: -padding, width: plan.width + 2 * padding, height: plan.height + 2 * padding };
  }

  function fitScale() {
    return Math.min(viewport.clientWidth / bounds.width, viewport.clientHeight / bounds.height);
  }

  function clampOffset(value, content, viewportSize) {
    if (content <= viewportSize) return (viewportSize - content) / 2;
    return Math.min(0, Math.max(viewportSize - content, value));
  }

  function renderView() {
    if (!bounds || viewport.hidden) return;
    const scale = fitScale() * view.zoom;
    const width = bounds.width * scale;
    const height = bounds.height * scale;
    view.x = clampOffset(view.x, width, viewport.clientWidth);
    view.y = clampOffset(view.y, height, viewport.clientHeight);
    stage.style.width = `${width}px`;
    stage.style.height = `${height}px`;
    stage.style.transform = `translate(${view.x}px, ${view.y}px)`;
    viewport.classList.toggle("map-can-pan", view.zoom > 1);
    zoomOut.disabled = view.zoom <= 1;
    zoomIn.disabled = view.zoom >= maxZoom;
  }

  function resetView() {
    view = { x: 0, y: 0, zoom: 1 };
    renderView();
  }

  function zoomAt(requested, from, to = from) {
    if (!bounds || viewport.hidden) return;
    const next = Math.min(maxZoom, Math.max(1, requested));
    const ratio = next / view.zoom;
    view.x = to.x - (from.x - view.x) * ratio;
    view.y = to.y - (from.y - view.y) * ratio;
    view.zoom = next;
    renderView();
  }

  function viewportCenter() {
    return { x: viewport.clientWidth / 2, y: viewport.clientHeight / 2 };
  }

  function selectPin(pin = null) {
    for (const otherPin of pins) {
      const selected = otherPin === pin;
      otherPin.setAttribute("aria-expanded", String(selected));
      document.getElementById(otherPin.getAttribute("aria-controls")).hidden = !selected;
    }
    for (const item of keyItems) {
      item.setAttribute("aria-expanded", String(item.dataset.mapKey === pin?.dataset.canteenIds));
    }
    document.dispatchEvent(new CustomEvent("canteen:map-selection", {
      detail: pin ? pin.dataset.canteenIds.split(" ") : [],
    }));
  }

  async function getPlan(floor) {
    if (!plans.has(floor.value)) {
      const response = await fetch(floor.dataset.planUrl);
      if (!response.ok) throw new Error("План недоступен");
      plans.set(floor.value, await response.json());
    }
    return plans.get(floor.value);
  }

  async function loadPlan(floor) {
    const id = ++loadId;
    activePlan = null;
    bounds = null;
    selectPin();
    for (const overlay of [...overlays, ...keyItems]) {
      overlay.hidden = overlay.dataset.mapFloor !== floor.value;
    }
    const hasPlaces = keyItems.some(item => !item.hidden);
    help.textContent = hasPlaces
      ? "Нажмите на метку, чтобы посмотреть карточку точки."
      : "На этом этаже в каталоге пока нет точек питания.";
    key.hidden = true;
    viewport.hidden = true;
    controls.hidden = true;
    progress.hidden = false;
    progress.textContent = `Загружаем план · ${floor.value} этаж…`;

    try {
      if (!context) throw new Error("План недоступен");
      const plan = await getPlan(floor);
      if (id !== loadId) return;
      activePlan = plan;
      bounds = fitBounds(plan);
      for (const overlay of overlays) {
        const x = (Number(overlay.dataset.mapX) - bounds.x) / bounds.width;
        const y = (Number(overlay.dataset.mapY) - bounds.y) / bounds.height;
        overlay.style.setProperty("--map-x", `${x * 100}%`);
        overlay.style.setProperty("--map-y", `${y * 100}%`);
      }
      drawPlan(plan);
      progress.hidden = true;
      viewport.hidden = false;
      controls.hidden = false;
      key.hidden = !hasPlaces;
      resetView();
    } catch {
      if (id === loadId) progress.textContent = "Не удалось показать план этажа. Ориентиры доступны в карточках столовых.";
    }
  }

  function pointInViewport(event) {
    const rect = viewport.getBoundingClientRect();
    return { x: event.clientX - rect.left, y: event.clientY - rect.top };
  }

  function midpoint(a, b) {
    return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
  }

  function distance(a, b) {
    return Math.hypot(a.x - b.x, a.y - b.y);
  }

  viewport.addEventListener("pointerdown", event => {
    const onPin = Boolean(event.target.closest("button"));
    if (event.button !== 0 || (onPin && event.pointerType !== "touch")) return;
    pointers.set(event.pointerId, pointInViewport(event));
    if (!onPin) {
      viewport.setPointerCapture(event.pointerId);
      viewport.classList.add("map-dragging");
    }
  });

  viewport.addEventListener("pointermove", event => {
    const previous = pointers.get(event.pointerId);
    if (!previous) return;
    const current = pointInViewport(event);
    pointers.set(event.pointerId, current);
    if (pointers.size === 2) {
      const second = [...pointers.entries()].find(([id]) => id !== event.pointerId)[1];
      const before = distance(previous, second);
      if (before) zoomAt(view.zoom * distance(current, second) / before, midpoint(previous, second), midpoint(current, second));
      return;
    }
    if (viewport.hasPointerCapture(event.pointerId)) {
      view.x += current.x - previous.x;
      view.y += current.y - previous.y;
      renderView();
    }
  });

  for (const event of ["pointerup", "pointercancel", "lostpointercapture"]) {
    viewport.addEventListener(event, pointer => {
      pointers.delete(pointer.pointerId);
      if (!pointers.size) viewport.classList.remove("map-dragging");
    });
  }

  viewport.addEventListener("wheel", event => {
    if (!dialog.open && !event.ctrlKey && !event.metaKey) return;
    event.preventDefault();
    zoomAt(view.zoom * (event.deltaY < 0 ? 1.15 : 1 / 1.15), pointInViewport(event));
  }, { passive: false });

  viewport.addEventListener("dblclick", event => {
    if (!event.target.closest("button")) zoomAt(view.zoom * 1.5, pointInViewport(event));
  });

  viewport.addEventListener("keydown", event => {
    if (event.target !== viewport) return;
    const steps = { ArrowLeft: [38, 0], ArrowRight: [-38, 0], ArrowUp: [0, 38], ArrowDown: [0, -38] };
    const step = steps[event.key];
    if (step) {
      event.preventDefault();
      view.x += step[0];
      view.y += step[1];
      renderView();
    } else if (event.key === "+" || event.key === "=" || event.key === "-") {
      event.preventDefault();
      zoomAt(view.zoom * (event.key === "-" ? 1 / 1.35 : 1.35), viewportCenter());
    }
  });

  const home = document.createComment("campus-map");
  panel.before(home);
  expand.addEventListener("click", () => {
    dialog.append(panel);
    expand.hidden = true;
    close.hidden = false;
    dialog.showModal();
    resetView();
    close.focus();
  });
  close.addEventListener("click", () => dialog.close());
  dialog.addEventListener("close", () => {
    home.after(panel);
    expand.hidden = false;
    close.hidden = true;
    resetView();
    expand.focus({ preventScroll: true });
  });

  for (const pin of pins) {
    pin.addEventListener("click", () => {
      selectPin(pin.getAttribute("aria-expanded") === "true" ? null : pin);
    });
  }

  function focusOnPlace(id) {
    const pin = pins.find(item => !item.hidden && item.dataset.canteenIds === id);
    if (!pin || viewport.hidden) return null;
    selectPin(pin);
    const rect = pin.getBoundingClientRect();
    const position = pointInViewport({ clientX: rect.x + rect.width / 2, clientY: rect.y + rect.height / 2 });
    zoomAt(Math.max(view.zoom, 1.8), position, viewportCenter());
    return pin;
  }

  for (const item of keyItems) {
    item.addEventListener("click", () => {
      if (item.getAttribute("aria-expanded") === "true") {
        selectPin();
      } else {
        focusOnPlace(item.dataset.mapKey);
      }
    });
  }

  document.addEventListener("canteen:locate", event => {
    const pin = focusOnPlace(event.detail);
    if (!pin) return;
    pin.focus({ preventScroll: true });
    panel.scrollIntoView({ block: "nearest" });
  });

  for (const floor of floors) {
    floor.addEventListener("change", () => loadPlan(floor));
  }
  new MutationObserver(() => {
    if (activePlan && bounds) drawPlan(activePlan);
  }).observe(document.documentElement, {
    attributes: true,
    attributeFilter: ["data-theme"],
  });
  new ResizeObserver(renderView).observe(viewport);

  zoomIn.addEventListener("click", () => zoomAt(view.zoom * 1.35, viewportCenter()));
  zoomOut.addEventListener("click", () => zoomAt(view.zoom / 1.35, viewportCenter()));
  zoomReset.addEventListener("click", resetView);
  loadPlan(floors.find(floor => floor.checked));
})();
