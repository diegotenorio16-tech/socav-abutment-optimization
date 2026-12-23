# -*- coding: utf-8 -*-
"""
ui/ayuda.py
Contenido del menu "Ayuda" por pantalla/paso ( correccion de
el proyecto tras revisar capturas reales): los cuadros de texto naranja largos
que antes vivian SIEMPRE visibles dentro del formulario principal (p.ej.
"Zona E.030: ... SOLO referencia...", "beta y theta fueron quemados en
0.0/90.0...", la nota sobre que GA/PSO/GWO redisenan la geometria, etc.) saturaban visualmente
el flujo de trabajo. Esa informacion NO se perdio: se movio a (a) un tooltip
sobre el campo/control correspondiente y (b) aqui, organizada por pantalla,
accesible desde el menu "Ayuda" del header (ui/main_window.py).

Cada entrada de AYUDA_POR_PASO es (titulo_dialogo, html). Se muestra con
ui/dialogo_html.py::DialogoHTML (ya existente, reutilizado sin cambios).
"""
from __future__ import annotations

_ESTILO = """
<style>
body { font-family: Arial, sans-serif; font-size: 10.5pt; }
h2 { color: #E8A33D; margin-top: 18px; }
h3 { color: #E8A33D; margin-top: 14px; }
p, li { line-height: 1.4; }
code { background-color: rgba(255,255,255,0.08); padding: 1px 4px; }
</style>
"""


def _pagina(titulo: str, cuerpo: str) -> str:
    return f"<html><head>{_ESTILO}</head><body><h2>{titulo}</h2>{cuerpo}</body></html>"


AYUDA_POR_PASO: dict[str, tuple[str, str]] = {
    "proyecto": (
        "Ayuda: Paso 1, Proyecto",
        _pagina(
            "Paso 1: Datos generales del proyecto",
            """
            <h3>Nombre del proyecto / puente</h3>
            <p>Es el nombre único del proyecto. Al escribirlo aquí se copia al campo
            "Nombre del proyecto / puente" del Paso 2 "Diseño del estribo"
            (allí se puede ajustar si hace falta). Aparece en los
            resultados y en los reportes PDF.</p>
            <h3>Ubicación y Zona E.030</h3>
            <p>La Zona E.030 que se muestra al elegir Departamento → Provincia →
            Distrito es <b>SOLO REFERENCIA</b> (Norma Técnica E.030 de Diseño
            Sismorresistente). El PGA y F_pga que realmente usa el cálculo sísmico
            del estribo (Manual de Puentes MTC 2018) siguen siendo entrada
            <b>MANUAL</b> del usuario en el Paso 2 "Diseño del estribo"; este paso
            NO los autocompleta. Ver <code>core/zonificacion.py</code> y el
            comentario de cabecera de ese módulo para el
            detalle de por qué ambas fuentes se mantienen separadas.</p>
            """,
        ),
    ),
    "estribo": (
        "Ayuda: Paso 2, Diseño del estribo",
        _pagina(
            "Paso 2: Diseño del estribo",
            """
            <h3>Valores por defecto: qué debe revisar usted</h3>
            <p>Un caso nuevo ya trae todos los campos llenos. Cada campo tiene un cuadrito de color:
            <b style='color:#29B6F6'>■ celeste</b> = dato de SU sitio o de SU puente (H, cotas, NAME,
            socavación, suelo del EMS, cargas del tablero, PGA, cajuela): el valor que trae es el de ejemplo
            solo como ejemplo y DEBE reemplazarlo; <b style='color:#27AE60'>■ verde</b> = valor típico
            documentado (f'c 210, fy 4200, γc 2.40, relleno γs 1.92 y φ 30°, kh = 0.5·kh0, h_BR 1.80 m,
            parapeto y cartelas usuales): puede dejarlo; <b style='color:#BB8FCE'>■ lila</b> = lo decide
            el optimizador (en el modo Verificar pasa a celeste porque es el diseño que se revisa). El botón
            "Valores por defecto y su fuente..." muestra la tabla completa con la fuente de cada valor, los
            precios unitarios (presupuesto de ejemplo, costo al 28-08-2024) y los factores normativos fijos.</p>
            <h3>Norma de diseño y criterio (configuración de fábrica)</h3>
            <p>Por defecto la norma es <b>"Ambas: MTC 2018 y AASHTO LRFD 2020 (envolvente)"</b>: cada
            diseño se calcula con el Manual de Puentes MTC 2018 y con AASHTO LRFD 2020, y solo se acepta si
            cumple las dos. En cada verificación manda la más exigente. Los resultados muestran dos columnas,
            una por norma, con su D/C, la verificación que gobierna y el veredicto ("Cumple ambas normas",
            "Cumple solo ..." o "No cumple"). También puede elegir una sola norma.</p>
            <p>El criterio por defecto es cumplir las verificaciones LRFD de la norma (D/C ≤ 1, acero, reglas
            de forma y desplante bajo la socavación). El índice de confiabilidad β se calcula y se muestra
            siempre, con las dos normas, pero no se exige. Si quiere exigirlo, marque "Exigir confiabilidad
            β ≥ 3.0": es un criterio adicional que la norma no pide y suele encarecer el diseño. El espacio
            de búsqueda ampliado viene marcado.</p>
            <h3>La geometría es solo SEMILLA de referencia</h3>
            <p>Las dimensiones que se ingresan aquí (H, D, B, Lp, t_sup, t_inf,
            bpar, hpar, e1, e2, t1, t2, hlosa) son solo la geometría de
            REFERENCIA/semilla, usada en el Paso 4 para comparar el óptimo con este
            diseño de referencia (para el caso de ejemplo, su estribo sintético). GA/PSO/GWO
            <b>redisenan por completo</b> B, Lp, D, t_inf, t_sup, hc, ov y h_dent
            dentro de un espacio de búsqueda que el motor deriva automáticamente de
            H; no es editable en esta pantalla.</p>
            <h3>Socavación general, local y total</h3>
            <p>"Socavación general" es la del cauce (ejemplo: 0.90 m, Lischtvan-Lebediev);
            "Socavación local" es la del pie del estribo, calculada con la fórmula del
            expediente (Froehlich, HIRE, Artamonov, etc.) o tomada de su estudio
            hidráulico, y se ingresa a mano (ejemplo: 1.10 m). La "Socavación total
            de diseño" se calcula sola como general + local (ejemplo: 2.00 m) y no
            se edita.</p>
            <h3>NAME y cota de terreno</h3>
            <p><b>NAME</b> es el nivel de aguas máximas extraordinarias del río (ejemplo:
            3494.00 msnm); fija el agua que empuja y levanta el estribo. La <b>cota del
            terreno natural para excavación</b> (ejemplo: 3496.00 msnm) define cuánto se excava y entra al costo.</p>
            <h3>Campos que entran y que no entran al cálculo</h3>
            <p>f'c, fy y γ_w sí entran al cálculo. q_R EMS es solo una referencia del
            estudio de suelos (campo de solo lectura): el programa calcula la capacidad
            portante por su cuenta con la fórmula de Vesic.</p>
            <h3>Alcance: solo estribos en voladizo</h3>
            <p>El programa diseña únicamente <b>estribos en voladizo</b>. Un alero o muro
            de contención no recibe las cargas que transmite el puente (peso del tablero,
            carga viva, frenado ni la fuerza sísmica de la superestructura) y necesita
            otros criterios de diseño, por eso no se ofrece como opción. En la tabla D/C
            del Paso 3 sí aparece la <b>etapa constructiva</b> (estribo sin tablero, antes
            de colocar el puente), que es una verificación del propio estribo.</p>
            <h3>q_adm en t/m² y su equivalencia en kg/cm²</h3>
            <p>El motor trabaja con q_adm en t/m². Si el estudio de suelos la da en
            kg/cm², multiplique por 10 (1 kg/cm² = 10 t/m²). ejemplo: 2.50 kg/cm² =
            25.0 t/m². Al lado del campo se muestra la equivalencia en vivo.</p>
            <h3>Parapeto y cajuela</h3>
            <p>El <b>parapeto</b> es el muro delgado de arriba (b_par × h_par) que sostiene
            el relleno detrás del tablero. La <b>cajuela</b> es el bloque ancho debajo del
            parapeto donde se apoya la viga (alto e1), con cartelas inferiores (alto e2) que
            vuelan t1 hacia el cauce y t2 hacia el relleno.</p>
            <h3>β (beta) y θ (theta)</h3>
            <p>β y θ fueron valores fijos (0.0°/90.0°) en versiones anteriores; ya son
            editables en <code>motor_estribo.cargas()</code>. AASHTO 3.11.5.3 /
            A11.3.1 exige <b>β &lt; φ</b> para que la ecuación de Coulomb/
            Mononobe-Okabe sea válida. Si β ≥ φ (o θ queda tan inclinado que
            Ka no tiene solución real) la optimización se bloquea con un mensaje
            claro, porque el motor no puede calcular el empuje.</p>
            <h3>¿El puente tiene vereda peatonal?</h3>
            <p>Si se marca esta casilla, la carga viva PLL+IM que se ingrese más
            abajo debe incluir también la carga peatonal (ver
            <code>core.caso.NOTA_CARGA_PEATONAL</code> para el criterio exacto de
            cómo combinarla): las cargas de la superestructura son un insumo
            externo, este software no las recalcula.</p>
            <h3>Valores recomendados de población e iteraciones</h3>
            <p>Prueba rápida: 30 × 50 (menos de medio minuto). Uso normal: GA 80 × 160,
            PSO 80 × 160 y GWO 50 × 160 (unos minutos por método según las pruebas del programa). Máxima precisión:
            150 × 300 (varios minutos). Más allá de eso el tiempo crece mucho y la mejora es pequeña o
            nula; los métodos tienen algo de azar, así que conviene correr los tres.</p>
            <h3>Algoritmo, Población/manada e Iteraciones</h3>
            <p>Los campos de Población/manada e Iteraciones se precargan con los
            valores de PRODUCCIÓN ya validados por el estudio de sensibilidad de
            hiperparámetros (ver
            estudio de sensibilidad del proyecto): GA
            pop=80/gens=160, PSO n=80/its=160, GWO n=50/its=160. El rango permitido es
            10-300 (población/manada) y 5-500 (iteraciones): por debajo del
            mínimo el algoritmo no tiene suficiente diversidad para operar
            (GA, en particular, necesita al menos 2 individuos para su
            elitismo interno; con población=1 el motor fallaba con un error
            críptico antes de esta corrección); por encima del máximo, el
            mismo estudio de sensibilidad muestra que no hay mejora (el
            tope existe para atrapar un error de tipeo, p.ej. un cero de
            más, que dejaría la optimización corriendo mucho más tiempo del
            necesario sin que el usuario lo note).</p>
            <h3>Estribo que se está diseñando (obligatorio)</h3>
            <p>Debe elegir "Derecho" o "Izquierdo" antes de poder ejecutar la
            optimización; así se evita confundir a cuál de los dos estribos corresponde
            el resultado del Paso 3.</p>
            """,
        ),
    ),
    "optimizacion": (
        "Ayuda: Paso 3, Optimización",
        _pagina(
            "Paso 3: Optimización (Resultados / Confiabilidad / Comparación / Diagrama / PDF)",
            """
            <h3>Memoria de cálculo en PDF y diagnóstico de sobredimensionado</h3>
            <p>La pestaña <b>Exportar PDF</b> genera la <b>memoria de cálculo estructural</b> completa del
            diseño óptimo o del diseño verificado: datos con su fuente, plano acotado, cargas con fórmulas,
            combinaciones LRFD, estabilidad por combinación con D/C, desplante, diseño de pantalla, talón y
            punta, β, cantidades y costo, con el artículo AASHTO / MTC de cada verificación y una comprobación
            interna de que cada valor recalculado coincide con el motor. En la pestaña <b>Verificación de
            diseño</b>, si el estribo cumple, el botón "Comparar con el diseño óptimo" dice si está
            sobredimensionado (el óptimo que cumple todo cuesta 10 % o más menos).</p>
            <h3>Códigos de las razones demanda/capacidad (DC)</h3>
            <p>Cada fila de la tabla de DC combina una combinación de carga AASHTO
            (p.ej. <b>Resistencia Ia</b> = carga viva mínima LL=0, <b>Resistencia
            Ib</b> = carga viva máxima, <b>Evento Extremo I</b> = con sismo,
            <b>Servicio I</b>) con un modo de falla (<b>DC_e</b> = excentricidad,
            <b>DC_desl</b> = deslizamiento, <b>DC_q</b> = presión de
            contacto/capacidad portante, <b>DC_interfaz</b> = corte en la
            interfaz zapata-concreto ciclópeo) y si se consideró o no la carga de
            la superestructura (puente).</p>
            <h3>Colores de la tabla D/C</h3>
            <p><b>Verde</b>: cumple con holgura (D/C ≤ 0.90). <b>Naranja</b>: cumple, pero
            cerca del límite (0.90 &lt; D/C ≤ 1.00); es normal en un diseño de costo mínimo,
            porque el optimizador recorta concreto hasta que alguna verificación queda
            justo al límite. <b>Rojo</b>: no cumple (D/C &gt; 1.00). Las filas "Etapa
            constructiva" verifican el estribo antes de colocar el tablero.</p>
            <h3>El valor 99.000 en la tabla de DC</h3>
            <p>Es un valor CENTINELA del motor (no un resultado numérico real):
            aparece cuando una razón demanda/capacidad sale no-finita o negativa.
            La causa más común es dejar <code>z_base</code>/<code>z_front</code>
            en 0 en el Paso 2 (defaults de "Caso nuevo"), lo que produce un
            tirante de agua físicamente absurdo (~3494 m). Si ve 99.000, revise
            las cotas del Paso 2 o cargue un caso ejemplo.</p>
            <h3>Volteo</h3>
            <p>Las filas de volteo (momento volcador / estabilizador) son
            <b>informativas</b>: no son restricción del diseño, el volteo se controla
            por su índice β (pestaña Confiabilidad).</p>
            <h3>Volver a optimizar</h3>
            <p>Relanza la corrida con los datos actuales del Paso 2 y los costos de este
            panel, con el algoritmo que elija al lado del botón. Sirve para correr GA,
            PSO y GWO seguidos y compararlos.</p>
            <h3>Confiabilidad</h3>
            <p>Tabla del índice β por modo de falla (deslizamiento, excentricidad,
            capacidad portante, volteo) y del sistema, con sismo y sin sismo, frente al
            β objetivo 3.0. "≥" indica que ese modo no falló en ninguna simulación.</p>
            <h3>Comparación</h3>
            <p>Tabla GA / PSO / GWO con costo, DC máximo, β y geometría de la última
            corrida de cada algoritmo en esta sesión; los que no se corrieron aparecen
            como "no ejecutado". Si las corridas usaron datos distintos, se avisa.</p>
            <h3>Diagrama del estribo</h3>
            <p>Muestra la sección transversal acotada del estribo (mismo nivel de
            detalle que el Excel de ejemplo: parapeto, cajuela, pantalla
            t_sup/t_inf, zapata con punta/talón, B, D, H). Antes de la primera
            corrida se muestra la geometría de REFERENCIA/semilla del Paso 2; se
            actualiza sola con la geometría ÓPTIMA cada vez que termina una
            corrida en la pestaña "Resultados".</p>
            <h3>Verificación de diseño (función complementaria)</h3>
            <p>La función principal es diseñar (optimizar). Además, con el botón "Verificar este
            diseño (sin optimizar)" del Paso 2, el programa revisa el estribo tal como está escrito en
            el formulario y muestra en esta pestaña el veredicto CUMPLE / NO CUMPLE, qué falla y hacia
            dónde corregir, la tabla D/C, β, el acero de cada sección, las cantidades y el costo directo.
            El PDF sale como "Verificación de diseño del estribo".</p>
            <h3>Desplante bajo la socavación</h3>
            <p>La cimentación (base de la zapata, o del ciclópeo si existe) debe quedar al menos 1.00 m
            por debajo del nivel socavado (terreno al pie menos socavación total), como pide el
            Manual de Puentes MTC 2018, Art. 1.2.4 (p. 48). AASHTO LRFD 2.6.4.4.2 pide lo mismo sin fijar
            un valor.</p>
            <h3>Exportar PDF</h3>
            <p>Genera el reporte PDF del diseño: datos de entrada, geometría óptima,
            costo, verificaciones, β y el dibujo acotado.</p>
            """,
        ),
    ),
    "estribo_optimizado": (
        "Ayuda: Paso 4, Estribo optimizado",
        _pagina(
            "Paso 4: Estribo óptimo frente al diseño de referencia",
            """
            <p>A la izquierda, el estribo con las dimensiones óptimas de la última
            corrida; a la derecha, el <b>diseño de referencia del propio caso</b>: las
            dimensiones que usted escribió en el Paso 2 (B, Lp, D, t_sup, t_inf, etc.),
            evaluadas con el mismo motor, los mismos precios unitarios y las mismas
            verificaciones. Los dos dibujos están a la <b>misma escala</b>.</p>
            <p>Si cargó el caso ejemplo, la referencia es su estribo sintético. Para otro puente,
            la referencia es lo que usted ingresó (por ejemplo, el diseño de su
            expediente o un predimensionamiento). Si ese diseño de referencia no cumple
            alguna verificación, el programa lo indica en lugar de comparar costos
            como si fuera válido.</p>
            """,
        ),
    ),
}
