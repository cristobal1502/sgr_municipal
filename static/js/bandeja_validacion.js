/* ============================================================
   bandeja_validacion.js — Pantalla del verificador: actividades
   realizadas según el estado de su evidencia. La decisión se toma
   en la ventana de evidencias.js.
   ============================================================ */
(() => {
  const $ = (id) => document.getElementById(id);
  const esc = SGR.esc;
  const VACIOS = {
    'Por validar': 'No hay evidencias esperando tu revisión.',
    'Sin evidencia': 'Todas las actividades realizadas tienen evidencia.'
  };
  let estado = 'Por validar';

  async function cargar(){
    const p = new URLSearchParams({ estado });
    if(SGR.delegacionActiva()) p.set('delegacion', SGR.delegacionActiva());
    if($('filtroTexto').value.trim()) p.set('q', $('filtroTexto').value.trim());
    let r;
    try { r = await SGR.get('validacion/?' + p); }
    catch(err) { SGR.alertaComun(err); return; }
    document.querySelectorAll('#resumen .summary-cell').forEach((b) => {
      b.classList.toggle('activo', b.dataset.estado === estado);
      b.querySelector('.summary-value').textContent = r.conteo[b.dataset.estado] || 0;
    });
    $('listaBody').innerHTML = r.actividades.map((a) => `
      <tr>
        <td class="code-cell">${esc(a.codigo)}</td>
        <td>${SGR.formatearFecha(a.ejecutadaEl)}</td>
        <td>${esc(a.responsableNombre)}<span class="due-note">${esc(a.delegacionNombre)}</span></td>
        <td>${esc(a.itemNombre)}<span class="due-note">${esc(a.tipoNombre)} · ${esc(a.subNombre)}</span></td>
        <td>${esc(a.descripcion)}${a.reenviada ? '<br><span class="badge val-correccion"><span class="dot"></span>Reenviada</span>' : ''}</td>
        <td><button type="button" class="btn-table" data-evidencias="${a.id}">${estado === 'Por validar' ? 'Revisar' : 'Ver'}</button></td>
      </tr>`).join('');
    $('emptyState').style.display = r.actividades.length ? 'none' : 'block';
    $('emptyState').textContent = VACIOS[estado] || 'No hay actividades en este estado.';
  }

  $('resumen').addEventListener('click', (e) => {
    const b = e.target.closest('[data-estado]');
    if(b){ estado = b.dataset.estado; cargar(); }
  });
  let espera;
  $('filtroTexto').addEventListener('input', () => { clearTimeout(espera); espera = setTimeout(cargar, 300); });
  document.addEventListener('sgr:validacion', cargar);
  cargar();
})();
