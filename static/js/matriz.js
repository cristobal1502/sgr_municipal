/* ============================================================
   matriz.js — Vista de equipo de la Matriz SGR.
   Muestra el avance grupal por ítem y por funcionario (semáforo),
   y permite al Delegado registrar ausencias y felicitaciones.
   ============================================================ */
(() => {
  const BTN = 'var(--red-primary)';
  const esc = SGR.esc;
  const $ = (id) => document.getElementById(id);

  const fDelegacion = $('mDelegacion');
  const fTrimestre = $('mTrimestre');
  const ausenciaBtn = $('ausenciaBtn');
  const felicitacionBtn = $('felicitacionBtn');
  const reclamoBtn = $('reclamoBtn');

  let datos = null;

  const hoy = () => new Date().toLocaleDateString('en-CA');
  const SEM_TXT = { verde: 'Verde', amarillo: 'Amarillo', rojo: 'Rojo' };
  const sem = (s, txt) => `<span class="sem ${s}">${esc(txt)}</span>`;
  const ancho = (pct) => Math.min(100, Math.round(pct / 120 * 100));  // la barra llega hasta 120%

  /* ---------- Carga ---------- */
  async function cargar(){
    const p = new URLSearchParams();
    const delegacion = fDelegacion.value || SGR.delegacionActiva();  // la primera vez: la elegida arriba
    if(delegacion) p.set('delegacion', delegacion);
    if(fTrimestre.value) p.set('trimestre', fTrimestre.value);
    try {
      datos = await SGR.get('matriz/?' + p.toString());
    } catch(err) {
      if(err.error === 'sin_delegacion'){
        Swal.fire({ icon: 'info', title: 'Sin delegación', text: 'Tu usuario no tiene delegaciones asignadas.', confirmButtonColor: BTN });
        return;
      }
      if(!SGR.alertaComun(err)) Swal.fire({ icon: 'error', title: 'No se pudo cargar la matriz', confirmButtonColor: BTN });
      return;
    }
    render();
  }

  function render(){
    if(!fDelegacion.options.length){
      fDelegacion.innerHTML = datos.delegaciones.map((d) => `<option value="${d.id}">${esc(d.nombre)}</option>`).join('');
    }
    fDelegacion.value = String(datos.delegacion.id);
    fTrimestre.innerHTML = datos.trimestres.map((t) =>
      `<option value="${t.valor}">${esc(t.nombre)} (${SGR.formatearFecha(t.desde).slice(0, 5)} – ${SGR.formatearFecha(t.hasta).slice(0, 5)})${t.situacion === 'Próximo' ? ' · próximo' : ''}</option>`).join('');
    fTrimestre.value = datos.trimestre;
    ausenciaBtn.hidden = felicitacionBtn.hidden = reclamoBtn.hidden = !datos.puedeGestionar;

    $('avisoTrimestre').hidden = datos.trimestreCreado || datos.situacion === 'Cerrado';

    const g = datos.grupo;
    $('kAvance').innerHTML = sem(g.semaforo, `${g.cumplimiento}%`);
    $('kEsperado').textContent = datos.situacion === 'Cerrado' ? 'trimestre cerrado' : `esperado a hoy: ${g.esperado}%`;
    $('kPuntos').textContent = `${g.total} / ${g.meta}`;
    $('kArrastre').textContent = [
      g.arrastre ? `incluye ${g.arrastre} de sobrante del ${datos.trimestreAnterior}` : '',
      g.descuento ? `${g.descuento} descontado${g.descuento === 1 ? '' : 's'} por reclamos` : ''
    ].filter(Boolean).join(' · ');
    $('kSemaforo').innerHTML = ['verde', 'amarillo', 'rojo']
      .map((c) => `${sem(c, String(g.conteo[c]))}`).join(' ');
    $('kEquilibrio').innerHTML = datos.equipo.length
      ? `${g.equilibrado ? 'Equilibrado' : 'Desbalanceado'}<div class="nota-equilibrio">Brecha entre funcionarios: ${g.brecha} punto${g.brecha === 1 ? '' : 's'} porcentual${g.brecha === 1 ? '' : 'es'}<br>${
          g.bajoLoEsperado ? `${g.bajoLoEsperado} de ${datos.equipo.length} bajo lo esperado` : 'Todos al día'}</div>`
      : '—';

    // Avance por ítem
    $('itemsEquipo').innerHTML = datos.items.length ? datos.items.map((i) => `
      <div class="goal-row">
        <div class="goal-top"><span class="goal-name">${esc(i.item)}</span>
          <span class="goal-figures"><b>${i.total}</b> / ${i.meta} pts${i.arrastre ? ` <span class="arrastre">(+${i.arrastre} sobrante)</span>` : ''}${i.descuento ? ` <span class="descuento">(−${i.descuento} reclamos)</span>` : ''} · ${sem(i.semaforo, i.cumplimiento + '%')}</span></div>
        <div class="meta-track"><div class="meta-fill ${i.semaforo}" style="width:${ancho(i.cumplimiento)}%"></div></div>
        <div class="meta-escala"><span>0%</span><span class="cien">100%</span><span>${datos.tope}%</span></div>
      </div>`).join('') : '<div class="empty-state">No hay ítems activos. Créalos en Administración → Ítems y metas.</div>';

    // Tabla por funcionario
    $('equipoHead').innerHTML = '<tr><th>Funcionario</th>' +
      datos.items.map((i) => `<th>${esc(i.item)}</th>`).join('') +
      '<th>Total</th><th>Disponibilidad</th></tr>';
    $('equipoBody').innerHTML = datos.equipo.map((m) => `
      <tr>
        <td class="funcionario">${esc(m.nombre)}<small>${esc(m.cargo)}</small>
          ${m.ausenteHoy ? '<span class="chip-ausente">Ausente hoy</span>' : ''}
          ${m.felicitaciones ? `<span class="chip">★ ${m.felicitaciones} felicitación${m.felicitaciones === 1 ? '' : 'es'}</span>` : ''}
          ${m.reclamos ? `<span class="chip chip-reclamo">${m.reclamos} reclamo${m.reclamos === 1 ? '' : 's'}</span>` : ''}</td>
        ${m.items.map((c) => `<td class="celda-item">${sem(c.semaforo, c.cumplimiento + '%')}
          <small>${c.total} / ${c.meta}${c.arrastre ? ` · +${c.arrastre} sobr.` : ''}${c.descuento ? ` · −${c.descuento} recl.` : ''}${c.enTope ? ' · tope' : ''}</small></td>`).join('')}
        <td class="celda-item">${sem(m.semaforo, m.cumplimiento + '%')}<small>${m.total} / ${m.meta}</small></td>
        <td class="celda-item">${m.disponibilidad}%<small>${m.diasAusente} día${m.diasAusente === 1 ? '' : 's'} ausente</small></td>
      </tr>`).join('');
    $('equipoVacio').style.display = datos.equipo.length ? 'none' : 'block';

    // Ausencias
    $('listaAusencias').innerHTML = datos.ausencias.length ? datos.ausencias.map((a) => `
      <li>
        <div class="linea1"><span>${esc(a.funcionario)}</span><span>${esc(a.tipo)}</span></div>
        <div class="linea3">${SGR.formatearFecha(a.desde)} – ${SGR.formatearFecha(a.hasta)}${a.observacion ? ' · ' + esc(a.observacion) : ''}</div>
        ${datos.puedeGestionar ? `<button type="button" class="btn-table danger" data-borrar-ausencia="${a.id}" style="margin-top:8px;">Eliminar</button>` : ''}
      </li>`).join('') : '<li class="vacio">Sin ausencias registradas en el trimestre.</li>';

    // Felicitaciones
    $('listaFelicitaciones').innerHTML = datos.felicitaciones.length ? datos.felicitaciones.map((f) => `
      <li>
        <div class="linea1"><span>${esc(f.funcionario)}</span><span>${SGR.formatearFecha(f.fecha)}</span></div>
        <div class="linea2">${esc(f.motivo)} — <i>${esc(f.emisor)}</i></div>
        <div class="linea3">Respaldo: ${esc(f.respaldoTipo)} · ${esc(f.respaldoReferencia)}</div>
      </li>`).join('') : '<li class="vacio">Sin felicitaciones registradas en el trimestre.</li>';

    // Reclamos
    $('listaReclamos').innerHTML = datos.reclamos.length ? datos.reclamos.map((r) => `
      <li>
        <div class="linea1"><span>${esc(r.funcionario)}</span><span class="descuento">−${r.puntos} pto${r.puntos === 1 ? '' : 's'} · ${esc(r.item)}</span></div>
        <div class="linea2">${esc(r.motivo)} — <i>${esc(r.reclamante)}</i></div>
        <div class="linea3">${SGR.formatearFecha(r.fecha)} · Respaldo: ${esc(r.respaldoTipo)} · ${esc(r.respaldoReferencia)}</div>
        ${datos.puedeGestionar ? `<button type="button" class="btn-table danger" data-borrar-reclamo="${r.id}" style="margin-top:8px;">Eliminar</button>` : ''}
      </li>`).join('') : '<li class="vacio">Sin reclamos registrados en el trimestre.</li>';
  }

  fDelegacion.addEventListener('change', cargar);
  fTrimestre.addEventListener('change', cargar);

  /* ---------- Errores de los formularios ---------- */
  const TEXTOS = {
    campo_vacio: ['Faltan datos', 'Completa todos los campos obligatorios.'],
    fecha_invalida: ['Fecha inválida', 'Revisa las fechas ingresadas.'],
    fecha_futura: ['Fecha no válida', 'La fecha no puede ser posterior a hoy.'],
    rango_invalido: ['Rango inválido', 'La fecha "hasta" debe ser igual o posterior a "desde" (máximo un año).'],
    ausencia_traslapada: ['Ausencia repetida', 'Ese funcionario ya tiene una ausencia registrada que se cruza con esas fechas.'],
    respaldo_informal: ['Respaldo no válido', 'La felicitación necesita un respaldo formal (carta, correo formal, oficio o libro). Los mensajes por WhatsApp, chat o redes sociales no valen.'],
    solo_delegado: ['Solo el Delegado', 'Únicamente el Delegado puede registrar ausencias y felicitaciones.'],
    referencia_invalida: ['Dato no válido', 'Revisa el funcionario y las opciones elegidas.'],
    texto_largo: ['Texto demasiado largo', 'Acorta el texto ingresado.'],
    texto_corto: ['Motivo muy corto', 'Describe el motivo del reclamo (al menos 10 caracteres).'],
    numero_invalido: ['Descuento no válido', 'Los puntos a descontar deben ser un número entre 1 y 5.']
  };
  function errorFormulario(err){
    if(err.error === 'prohibido' || err.error === 'trimestre_no_creado' || err.error === 'no_autenticado' || err.error === 'sin_conexion'){
      if(SGR.alertaComun(err)) return;
    }
    const [title, text] = TEXTOS[err.error] || ['No se pudo guardar', 'Revisa los datos e inténtalo nuevamente.'];
    Swal.fire({ icon: 'warning', title, text, confirmButtonColor: BTN });
  }

  const opcionesEquipo = () => datos.equipo.map((m) => `<option value="${m.id}">${esc(m.nombre)}</option>`).join('');
  const opcionesLista = (lista) => lista.map((x) => `<option>${esc(x)}</option>`).join('');
  const campo = (label, control) => `<div class="field" style="text-align:left;"><label>${label}</label>${control}</div>`;

  // Valida el formulario del popup con las mismas reglas en vivo; si falla, el popup no se cierra.
  function formularioInvalido(){
    const malo = SGRValidar.validarTodo(Swal.getHtmlContainer());
    if(!malo) return false;
    Swal.showValidationMessage('Revisa los campos marcados en rojo.');
    malo.focus();
    return true;
  }

  /* ---------- Ausencias (solo Delegado) ---------- */
  ausenciaBtn.addEventListener('click', async () => {
    const res = await Swal.fire({
      title: 'Registrar ausencia', width: 640, customClass: { popup: 'swal-form' },
      html: '<div class="field-group-2">' +
        campo('Funcionario *', `<select id="sFun">${opcionesEquipo()}</select>`) +
        campo('Tipo *', `<select id="sTipo">${opcionesLista(datos.tiposAusencia)}</select>`) + '</div>' +
        '<div class="field-group-2">' +
        campo('Desde *', `<input type="date" id="sDesde" value="${hoy()}" data-requerido>`) +
        campo('Hasta *', `<input type="date" id="sHasta" value="${hoy()}" data-requerido>`) + '</div>' +
        campo('Observación', '<input type="text" id="sObs" maxlength="200" placeholder="Opcional">') +
        '<p class="field-hint" style="text-align:left;">La meta del funcionario se rebaja en proporción a los días hábiles ausentes.</p>',
      showCancelButton: true, confirmButtonText: 'Guardar', cancelButtonText: 'Cancelar', confirmButtonColor: BTN,
      preConfirm: () => (formularioInvalido() ? false : {
        delegacionId: datos.delegacion.id, funcionarioId: Number($('sFun').value), tipo: $('sTipo').value,
        desde: $('sDesde').value, hasta: $('sHasta').value, observacion: $('sObs').value.trim()
      })
    });
    if(!res.isConfirmed) return;
    try {
      await SGR.post('ausencias/', res.value);
      await cargar();
      Swal.fire({ icon: 'success', title: 'Ausencia registrada', text: 'La meta del trimestre se ajustó automáticamente.', timer: 1800, showConfirmButton: false });
    } catch(err) { errorFormulario(err); }
  });

  $('listaAusencias').addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-borrar-ausencia]');
    if(!btn) return;
    const ok = await Swal.fire({ icon: 'warning', title: '¿Eliminar la ausencia?', text: 'La meta del funcionario volverá a calcularse.',
      showCancelButton: true, confirmButtonText: 'Eliminar', cancelButtonText: 'Cancelar', confirmButtonColor: BTN });
    if(!ok.isConfirmed) return;
    try {
      await SGR.eliminar('ausencias', Number(btn.dataset.borrarAusencia));
      await cargar();
    } catch(err) { errorFormulario(err); }
  });

  /* ---------- Felicitaciones (solo Delegado, con respaldo formal) ---------- */
  felicitacionBtn.addEventListener('click', async () => {
    const res = await Swal.fire({
      title: 'Registrar felicitación', width: 640, customClass: { popup: 'swal-form' },
      html: '<div class="field-group-2">' +
        campo('Funcionario felicitado *', `<select id="sFun">${opcionesEquipo()}</select>`) +
        campo('Fecha *', `<input type="date" id="sFecha" value="${hoy()}" max="${hoy()}">`) + '</div>' +
        campo('Quién felicita *', '<input type="text" id="sEmisor" maxlength="150" placeholder="Vecino(a), junta de vecinos, institución…" data-validar="nombre" data-requerido>') +
        campo('Motivo *', '<textarea id="sMotivo" rows="2" placeholder="Qué destacó del funcionario" data-validar="texto:10" data-requerido></textarea>') +
        '<div class="field-group-2">' +
        campo('Tipo de respaldo *', `<select id="sResp">${opcionesLista(datos.tiposRespaldo)}</select>`) +
        campo('Referencia del respaldo *', '<input type="text" id="sRef" maxlength="120" placeholder="Folio, N° de oficio, fecha…" data-validar="texto:4" data-requerido>') + '</div>' +
        '<p class="field-hint" style="text-align:left;">No valen mensajes informales por WhatsApp, chat o redes sociales.</p>',
      showCancelButton: true, confirmButtonText: 'Guardar', cancelButtonText: 'Cancelar', confirmButtonColor: BTN,
      preConfirm: () => (formularioInvalido() ? false : {
        delegacionId: datos.delegacion.id, funcionarioId: Number($('sFun').value), fecha: $('sFecha').value,
        emisor: $('sEmisor').value.trim(), motivo: $('sMotivo').value.trim(),
        respaldoTipo: $('sResp').value, respaldoReferencia: $('sRef').value.trim()
      })
    });
    if(!res.isConfirmed) return;
    try {
      await SGR.post('felicitaciones/', res.value);
      await cargar();
      Swal.fire({ icon: 'success', title: 'Felicitación registrada', timer: 1500, showConfirmButton: false });
    } catch(err) { errorFormulario(err); }
  });

  /* ---------- Reclamos (solo Delegado, con respaldo formal; descuentan puntos) ---------- */
  reclamoBtn.addEventListener('click', async () => {
    const res = await Swal.fire({
      title: 'Registrar reclamo', width: 640, customClass: { popup: 'swal-form' },
      html: '<div class="field-group-2">' +
        campo('Funcionario reclamado *', `<select id="sFun">${opcionesEquipo()}</select>`) +
        campo('Fecha *', `<input type="date" id="sFecha" value="${hoy()}" max="${hoy()}">`) + '</div>' +
        campo('Quién reclama *', '<input type="text" id="sReclamante" maxlength="150" placeholder="Vecino(a), junta de vecinos, institución…" data-validar="nombre" data-requerido>') +
        campo('Motivo *', '<textarea id="sMotivo" rows="2" placeholder="Qué ocurrió" data-validar="texto:10" data-requerido></textarea>') +
        '<div class="field-group-2">' +
        campo('Ítem al que descuenta *', `<select id="sItem">${datos.itemsCatalogo.map((i) => `<option value="${i.id}">${esc(i.nombre)}</option>`).join('')}</select>`) +
        campo('Puntos a descontar *', `<input type="number" id="sPuntos" value="1" min="1" max="${datos.maxDescuento}" step="1" data-validar="entero" data-requerido>`) + '</div>' +
        '<div class="field-group-2">' +
        campo('Tipo de respaldo *', `<select id="sResp">${opcionesLista(datos.tiposRespaldo)}</select>`) +
        campo('Referencia del respaldo *', '<input type="text" id="sRef" maxlength="120" placeholder="Folio, N° de oficio, fecha…" data-validar="texto:4" data-requerido>') + '</div>' +
        '<p class="field-hint" style="text-align:left;">Descuenta los puntos del ítem en el trimestre de la fecha. No valen reclamos informales por WhatsApp, chat o redes sociales.</p>',
      showCancelButton: true, confirmButtonText: 'Guardar', cancelButtonText: 'Cancelar', confirmButtonColor: BTN,
      preConfirm: () => (formularioInvalido() ? false : {
        delegacionId: datos.delegacion.id, funcionarioId: Number($('sFun').value), fecha: $('sFecha').value,
        reclamante: $('sReclamante').value.trim(), motivo: $('sMotivo').value.trim(),
        itemId: Number($('sItem').value), puntos: Number($('sPuntos').value),
        respaldoTipo: $('sResp').value, respaldoReferencia: $('sRef').value.trim()
      })
    });
    if(!res.isConfirmed) return;
    try {
      const r = await SGR.post('reclamos/', res.value);
      await cargar();
      Swal.fire({ icon: 'success', title: 'Reclamo registrado',
        text: `Se descontaron ${r.puntos} punto${r.puntos === 1 ? '' : 's'} de «${r.item}» a ${r.funcionario}.`, timer: 2400, showConfirmButton: false });
    } catch(err) { errorFormulario(err); }
  });

  $('listaReclamos').addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-borrar-reclamo]');
    if(!btn) return;
    const ok = await Swal.fire({ icon: 'warning', title: '¿Eliminar el reclamo?', text: 'Se devolverán los puntos descontados.',
      showCancelButton: true, confirmButtonText: 'Eliminar', cancelButtonText: 'Cancelar', confirmButtonColor: BTN });
    if(!ok.isConfirmed) return;
    try {
      await SGR.eliminar('reclamos', Number(btn.dataset.borrarReclamo));
      await cargar();
    } catch(err) { errorFormulario(err); }
  });

  /* ---------- Init ---------- */
  cargar();
})();
