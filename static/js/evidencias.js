/* ============================================================
   evidencias.js — Ventana «Evidencia y validación» de una actividad.
   La usan Ingreso, Tubo, Búsqueda y Validación: cualquier botón con
   data-evidencias="<id de la atención>" la abre.
   Aquí el funcionario adjunta fotos o PDF y el verificador decide.
   Al cambiar algo avisa con el evento «sgr:validacion» para que la
   pantalla vuelva a cargar sus datos.
   ============================================================ */
const SGREvidencias = (() => {
  const esc = SGR.esc;
  const URL_ARCHIVO = (id) => `${document.body.dataset.api}evidencias/${id}/`;
  const CLASES = { 'Por validar': 'val-espera', 'Aprobada': 'val-aprobada', 'Corrección solicitada': 'val-correccion', 'Rechazada': 'val-rechazada' };
  const PROPIA = 'Debe validarla otra persona: tú la realizaste, la registraste o le subiste evidencia.';

  const etiqueta = (texto, clase) => `<span class="badge ${clase}"><span class="dot"></span>${esc(texto)}</span>`;
  const etiquetaValidacion = (a) => a.validacion === 'Por validar' && !a.evidencias
    ? etiqueta('Falta evidencia', 'val-correccion') : etiqueta(a.validacion, CLASES[a.validacion]);

  /** En qué va el punto de una actividad realizada (tablas y tarjetas). */
  function resumen(a){
    if(a.estado !== 'Ejecutada') return '';
    if(a.puntaje) return '<span class="puntaje-cell">+1 pto</span>';
    if(a.validacion === 'Aprobada') return '<span class="due-note">0 pts · ítem sobre 120%</span>';
    if(a.validacion) return etiquetaValidacion(a);
    return `<span class="due-note">0 pts · ${a.clasificacion === 'Otra gestión' ? 'otra gestión' : 'datos incompletos'}</span>`;
  }

  function boton(a){
    if(!a.validacion) return '';
    // la acción se ofrece solo a quien le corresponde; el resto abre la ventana para consultar
    const corregir = a.aCargo && a.plazoRespuesta && !a.plazoVencido;
    const texto = corregir ? 'Corregir o apelar' : a.aCargo && a.validacion === 'Por validar' && !a.evidencias ? 'Adjuntar' : `Evidencia (${a.evidencias})`;
    const plazo = a.plazoRespuesta ? `<span class="due-note${a.plazoVencido ? ' vencido' : ''}">${a.plazoVencido ? 'Plazo vencido el' : a.aCargo ? 'Hasta el' : 'Puede apelar hasta el'} ${SGR.formatearFecha(a.plazoRespuesta)}</span>` : '';
    return `<button type="button" class="btn-table" data-evidencias="${a.id}">${texto}</button>${plazo}`;
  }

  /* ---------- Contenido de la ventana ---------- */
  const tamano = (b) => b >= 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1024))} KB`;

  function tarjetaArchivo(e){
    const vista = e.tipo === 'pdf' ? '<span class="evi-pdf">PDF</span>' : `<img src="${URL_ARCHIVO(e.id)}" alt="Evidencia ${esc(e.codigo)}">`;
    return `<li class="evi">
      <a class="evi-vista" href="${URL_ARCHIVO(e.id)}" target="_blank" rel="noopener">${vista}</a>
      <div class="evi-datos"><b>${esc(e.codigo)}</b><span class="due-note">${esc(e.nombre)} · ${tamano(e.tamano)}</span>
        <span class="due-note">${esc(e.subidaPor)}, ${esc(e.subidaEl)}</span></div>
      ${e.puedeQuitar ? `<button type="button" class="btn-table" data-quitar="${e.id}" aria-label="Quitar ${esc(e.codigo)}">Quitar</button>` : ''}
    </li>`;
  }

  function bloqueSubir(d){
    if(!d.puedeSubir) return '';
    const aviso = d.esVerificador ? ' Si la subes tú, tendrá que validarla otra persona.' : '';
    return `<div class="evi-subir">
      <input type="file" id="eviArchivo" class="evi-input" accept="image/jpeg,image/png,application/pdf">
      <label class="btn-secondary" for="eviArchivo">Adjuntar foto o PDF</label>
      <span class="due-note">JPG, PNG o PDF, hasta ${d.maxMb} MB.${aviso}</span></div>`;
  }

  function bloqueHistorial(d){
    if(!d.historial.length) return '';
    return `<h3>Historial</h3><ul class="evi-historial">${d.historial.map((v) => `
      <li><b>${esc(v.resultado)}</b> <span class="due-note">${esc(v.verificador)}, ${esc(v.fecha)}</span>${v.observacion ? `<p>${esc(v.observacion)}</p>` : ''}${v.respuesta ? `
        <div class="evi-respuesta"><b>Reenviada</b> <span class="due-note">${esc(v.respondidaPor)}, ${esc(v.respondidaEl)}</span><p>${esc(v.respuesta)}</p>${
          v.descripcionAnterior ? `<p class="evi-anterior">Cambió la descripción. Antes decía: ${esc(v.descripcionAnterior)}</p>` : ''}</div>` : ''}</li>`).join('')}</ul>`;
  }

  function bloqueReenviar(d){
    const a = d.atencion;
    if(!a.plazoRespuesta) return '';
    if(a.plazoVencido) return `<p class="evi-aviso">El plazo para corregir o apelar venció el ${SGR.formatearFecha(a.plazoRespuesta)}: la decisión quedó firme.</p>`;
    if(!d.puedeReenviar) return '';
    const apela = a.validacion === 'Rechazada';
    return `<h3>${apela ? 'Corregir o apelar' : 'Corregir y reenviar'}</h3>
      <p class="evi-aviso evi-plazo">Tienes hasta el ${SGR.formatearFecha(a.plazoRespuesta)}. Adjunta arriba lo que falte, explica el cambio y reenvíala.</p>
      <label for="eviDesc" class="evi-label">Descripción de la actividad <span class="opcional">cámbiala solo si hace falta</span></label>
      <textarea id="eviDesc">${esc(a.descripcion)}</textarea>
      <label for="eviResp" class="evi-label">${apela ? '¿Qué corregiste, o por qué no estás de acuerdo?' : '¿Qué corregiste?'} <span class="required">*</span></label>
      <textarea id="eviResp" maxlength="500"></textarea>
      <div class="evi-decidir"><button type="button" class="btn-primary" data-reenviar>Reenviar a revisión</button></div>`;
  }

  function bloqueDecision(d){
    if(d.esPropia && d.atencion.validacion === 'Por validar') return `<p class="evi-aviso">${PROPIA}</p>`;
    if(!d.puedeValidar && !d.puedeAnular) return '';
    const botones = d.puedeAnular
      ? '<button type="button" class="btn-secondary" data-decidir="Rechazada">Anular y quitar el punto</button>'
      : `<button type="button" class="btn-secondary" data-decidir="Rechazada">Rechazar</button>
         <button type="button" class="btn-secondary" data-decidir="Corrección solicitada">Pedir corrección</button>
         <button type="button" class="btn-primary" data-decidir="Aprobada" ${d.evidencias.length ? '' : 'disabled title="Falta la evidencia"'}>Aprobar</button>`;
    return `<h3>${d.puedeAnular ? 'Anular la aprobación' : 'Tu decisión'}</h3>
      <label for="eviObs" class="evi-label">Observación <span class="opcional">${d.puedeAnular ? 'obligatoria' : 'obligatoria si no apruebas'}</span></label>
      <textarea id="eviObs" maxlength="500" placeholder="Qué falta o qué está mal"></textarea>
      <div class="evi-decidir">${botones}</div>`;
  }

  function contenido(d){
    const a = d.atencion;
    return `<div class="evi-modal">
      <p class="evi-estado">${etiquetaValidacion(a)}<span>${esc(a.itemNombre)} · ${esc(a.responsableNombre)} · realizada el ${SGR.formatearFecha(a.ejecutadaEl)}</span></p>
      <p class="evi-descripcion">${esc(a.descripcion)}</p>
      <h3>Evidencias</h3>
      ${d.evidencias.length ? `<ul class="evi-lista">${d.evidencias.map(tarjetaArchivo).join('')}</ul>`
        : `<p class="due-note">${a.validacion === 'Aprobada' ? 'Sin archivos.' : 'Todavía no hay archivos. Sin evidencia la actividad no se puede aprobar ni suma su punto.'}</p>`}
      ${bloqueSubir(d)}${bloqueHistorial(d)}${bloqueReenviar(d)}${bloqueDecision(d)}
      <p class="evi-error" role="alert"></p>
    </div>`;
  }

  /* ---------- Errores propios de esta ventana ---------- */
  function textoError(err, d){
    const { maxMb } = d;
    if(err.status === 413) return `El archivo supera el tamaño que acepta el servidor.`;
    switch(err.error){
      case 'archivo_formato': return 'Ese archivo no sirve como evidencia: usa una foto JPG o PNG, o un PDF.';
      case 'archivo_grande': return `El archivo supera los ${maxMb} MB.`;
      case 'archivo_maximo': return `Esta actividad ya tiene el máximo de ${err.detalle} archivos.`;
      case 'plazo_vencido': return `El plazo para corregir o apelar venció el ${SGR.formatearFecha(err.detalle)}.`;
      case 'nada_que_corregir': return 'Esta actividad ya no está esperando una corrección. Cierra la ventana y vuelve a abrirla.';
      case 'texto_corto': return 'La descripción debe tener al menos 10 caracteres.';
      case 'campo_vacio': return err.campo === 'respuesta' ? 'Explica qué corregiste o por qué apelas: es lo que leerá quien la revise.' : err.campo === 'observacion' ? 'Escribe la observación: el funcionario necesita saber qué corregir.' : 'Elige un archivo que no esté vacío.';
      case 'sin_evidencia': return d.puedeReenviar ? 'Adjunta al menos una evidencia antes de reenviarla.' : 'No se puede aprobar sin evidencia.';
      case 'validacion_propia': return PROPIA;
      case 'ya_validada': return 'Otra persona ya tomó una decisión sobre esta actividad. Cierra la ventana y vuelve a abrirla.';
      case 'evidencia_revisada': return 'Un verificador ya revisó esta evidencia: no se puede quitar.';
    }
    return '';
  }

  /* ---------- Abrir y escuchar ---------- */
  async function abrir(id){
    let d;
    try { d = await SGR.get(`atenciones/${id}/validacion/`); }
    catch(err) { SGR.alertaComun(err); return; }
    let cambio = false, ocupado = false;

    await Swal.fire({
      title: `${esc(d.atencion.codigo)} · Evidencia y validación`, html: contenido(d), width: 640,
      showConfirmButton: false, showCloseButton: true, customClass: { popup: 'swal-form' },
      didOpen: (popup) => {
        const zona = popup.querySelector('.swal2-html-container');
        const avisar = (texto) => { zona.querySelector('.evi-error').textContent = texto; };

        async function hacer(accion, conservar = false){
          if(ocupado) return;
          ocupado = true;
          zona.setAttribute('aria-busy', 'true');
          avisar('');
          try {
            d = await accion();
            cambio = true;
            // lo que se estaba escribiendo no se pierde al adjuntar o quitar un archivo
            const escrito = ['eviDesc', 'eviResp', 'eviObs'].map((i) => [i, (zona.querySelector(`#${i}`) || {}).value]);
            zona.innerHTML = contenido(d);
            if(conservar) escrito.forEach(([i, v]) => { const c = zona.querySelector(`#${i}`); if(c && v !== undefined) c.value = v; });
            if(d.alerta) avisar(`Aprobada, pero no suma: «${d.alerta.item}» ya está en ${d.alerta.cumplimiento}% del ${d.alerta.trimestre} (tope de 120%).`);
          } catch(err) {
            const texto = textoError(err, d);
            if(texto) avisar(texto); else SGR.alertaComun(err);
          } finally {
            ocupado = false;
            zona.removeAttribute('aria-busy');
          }
        }

        zona.addEventListener('change', (e) => {
          if(e.target.id !== 'eviArchivo' || !e.target.files.length) return;
          const archivo = e.target.files[0];
          e.target.value = '';
          if(archivo.size > d.maxMb * 1048576){ avisar(`El archivo supera los ${d.maxMb} MB.`); return; }
          const datos = new FormData();
          datos.append('archivo', archivo);
          hacer(() => SGR.post(`atenciones/${id}/evidencias/`, datos), true);
        });
        zona.addEventListener('click', (e) => {
          const quitar = e.target.closest('[data-quitar]');
          const decidir = e.target.closest('[data-decidir]');
          if(quitar) hacer(() => SGR.quitar(`evidencias/${quitar.dataset.quitar}/`), true);
          if(e.target.closest('[data-reenviar]')) hacer(() => SGR.post(`atenciones/${id}/reenviar/`,
            { respuesta: zona.querySelector('#eviResp').value.trim(), descripcion: zona.querySelector('#eviDesc').value.trim() }));
          if(decidir) hacer(() => SGR.post(`atenciones/${id}/validacion/`,
            { resultado: decidir.dataset.decidir, observacion: zona.querySelector('#eviObs').value.trim() }));
        });
      }
    });
    if(cambio) document.dispatchEvent(new CustomEvent('sgr:validacion'));
  }

  document.addEventListener('click', (e) => {
    const b = e.target.closest('[data-evidencias]');
    if(b) abrir(Number(b.dataset.evidencias));
  });

  return { abrir, resumen, boton };
})();
