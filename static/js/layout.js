/* ============================================================
   layout.js — partes comunes de todas las pantallas:
   1) botón del menú lateral: en computador lo contrae a solo íconos (la
      preferencia se guarda en el navegador; la clase se aplica antes de
      pintar con un script corto en el <head>) y en teléfono lo abre y lo
      cierra sobre la página;
   2) selector de delegación de la barra superior (la elección se guarda
      en la sesión del servidor, así todas las pantallas la respetan);
   3) tablas en teléfono: cada fila se muestra como una ficha, y cada dato
      lleva el nombre de su columna (data-label, lo usa styles.css).
   ============================================================ */
(() => {
  const CLAVE = 'sgr.menu';
  const raiz = document.documentElement;
  const boton = document.getElementById('sidebarToggle');

  // Al estar contraído no se ve el texto: cada ícono muestra su nombre al pasar el mouse.
  document.querySelectorAll('.sidebar .nav-item').forEach((item) => {
    const nombre = item.textContent.replace(/\s+/g, ' ').replace(/\badmin\b/, '').trim();
    if(nombre){
      item.setAttribute('aria-label', nombre);
      item.dataset.nombre = nombre;
    }
  });

  function aplicar(contraido){
    raiz.classList.toggle('sidebar-collapsed', contraido);
    document.querySelectorAll('.sidebar .nav-item').forEach((item) => {
      if(contraido && item.dataset.nombre) item.title = item.dataset.nombre;
      else item.removeAttribute('title');
    });
    if(boton){
      boton.setAttribute('aria-expanded', String(!contraido));
      boton.setAttribute('aria-label', contraido ? 'Expandir menú' : 'Contraer menú');
      boton.title = contraido ? 'Expandir menú' : 'Contraer menú';
    }
  }

  /* ---------- Teléfono: el menú se abre sobre la página ---------- */
  const telefono = window.matchMedia('(max-width: 880px)');
  const menu = document.getElementById('menuLateral');

  function abrirMenu(abierto){
    raiz.classList.toggle('menu-abierto', abierto);
    if(!boton) return;
    boton.setAttribute('aria-expanded', String(abierto));
    boton.setAttribute('aria-label', abierto ? 'Cerrar menú' : 'Abrir menú');
    boton.title = abierto ? 'Cerrar menú' : 'Abrir menú';
  }
  function segunPantalla(){
    abrirMenu(false);
    if(!telefono.matches) aplicar(raiz.classList.contains('sidebar-collapsed'));
  }
  segunPantalla();
  telefono.addEventListener('change', segunPantalla);
  document.addEventListener('click', (e) => {
    if(raiz.classList.contains('menu-abierto') && !menu.contains(e.target) && !boton.contains(e.target)) abrirMenu(false);
  });
  document.addEventListener('keydown', (e) => {
    if(e.key === 'Escape' && raiz.classList.contains('menu-abierto')){ abrirMenu(false); boton.focus(); }
  });

  if(boton){
    boton.addEventListener('click', () => {
      if(telefono.matches){ abrirMenu(!raiz.classList.contains('menu-abierto')); return; }
      const contraido = !raiz.classList.contains('sidebar-collapsed');
      aplicar(contraido);
      try { localStorage.setItem(CLAVE, contraido ? 'contraido' : 'expandido'); } catch(e) { /* sin almacenamiento: solo dura esta página */ }
    });
  }
})();

/* ---------- Selector de delegación ---------- */
(() => {
  const boton = document.getElementById('delegacionBtn');
  const menu = document.getElementById('delegacionMenu');
  if(!boton || !menu) return;
  const opciones = () => [...menu.querySelectorAll('.delegacion-opcion')];

  function abrir(){
    menu.hidden = false;
    boton.setAttribute('aria-expanded', 'true');
    (menu.querySelector('.delegacion-opcion.activa') || opciones()[0]).focus();
  }
  function cerrar(devolverFoco){
    menu.hidden = true;
    boton.setAttribute('aria-expanded', 'false');
    if(devolverFoco) boton.focus();
  }

  boton.addEventListener('click', () => (menu.hidden ? abrir() : cerrar(false)));
  document.addEventListener('click', (e) => {
    if(!menu.hidden && !menu.contains(e.target) && !boton.contains(e.target)) cerrar(false);
  });
  menu.addEventListener('keydown', (e) => {
    const lista = opciones();
    const i = lista.indexOf(document.activeElement);
    if(e.key === 'Escape'){ e.preventDefault(); cerrar(true); }
    if(e.key === 'ArrowDown'){ e.preventDefault(); lista.at((i + 1) % lista.length).focus(); }
    if(e.key === 'ArrowUp'){ e.preventDefault(); lista.at((i - 1 + lista.length) % lista.length).focus(); }
  });
  // Mientras se recarga la página, se marca la opción elegida para que se note el clic.
  menu.addEventListener('submit', (e) => {
    opciones().forEach((o) => o.classList.toggle('activa', o === e.submitter));
    boton.classList.add('cargando');
  });
})();

/* ---------- Tablas en teléfono ---------- */
(() => {
  // La Matriz se lee cruzando filas y columnas: esa se mantiene como tabla y se desliza hacia el lado.
  document.querySelectorAll('.history-table:not(.matriz-tabla)').forEach((tabla) => {
    function rotular(){
      const titulos = [...tabla.querySelectorAll('thead th')].map((th) => th.textContent.trim());
      tabla.querySelectorAll('tbody tr').forEach((fila) => {
        [...fila.cells].forEach((celda, i) => { if(celda.colSpan === 1) celda.dataset.label = titulos[i] || ''; });
      });
    }
    rotular();
    new MutationObserver(rotular).observe(tabla, { childList: true, subtree: true });
  });
})();
