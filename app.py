import os
import re
from openai import OpenAI
from flask import Flask, render_template, request, redirect, url_for, flash
from werkzeug.utils import secure_filename
from sqlalchemy import or_, select, text
from models import SessionLocal, init_db, CorpusEntry, GlossaryItem, Document, engine
from parser import extract_text_from_file
from config import config

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# Configuración de IA desde config.py
AI_PROVIDER = config.AI_PROVIDER
AI_MODEL = config.AI_MODEL
AI_API_KEY = config.AI_API_KEY

def get_ai_client():
    base_url = None
    if AI_PROVIDER == "openrouter":
        base_url = config.OPENROUTER_BASE_URL
    elif AI_PROVIDER == "ollama":
        base_url = config.OLLAMA_BASE_URL
    return OpenAI(api_key=AI_API_KEY, base_url=base_url)

def has_api_key():
    if AI_PROVIDER in ["openai", "openrouter"]:
        return bool(AI_API_KEY)
    elif AI_PROVIDER == "ollama":
        return True  # Ollama no requiere clave
    return False

def fragment_text(text, max_fragment_size=2500):
    """
    Fragmenta un texto en trozos para traducción sin perder contexto.
    Intenta partir en puntos (.) o espacios para no cortar palabras.
    """
    if len(text) <= max_fragment_size:
        return [text]
    
    fragments = []
    current_fragment = ""
    sentences = text.split(". ")
    
    for i, sentence in enumerate(sentences):
        if not sentence.strip():
            continue
        
        # Agregar el punto de vuelta excepto para la última sentencia
        sentence_with_dot = sentence + (". " if i < len(sentences) - 1 else "")
        
        if len(current_fragment) + len(sentence_with_dot) <= max_fragment_size:
            current_fragment += sentence_with_dot
        else:
            if current_fragment:
                fragments.append(current_fragment.strip())
            current_fragment = sentence_with_dot
    
    if current_fragment:
        fragments.append(current_fragment.strip())
    
    return fragments or [text]

def translate_large_text(text, category, source_lang="es", target_lang="it"):
    """
    Traduce texto potencialmente largo, fragmentándolo si es necesario.
    Mantiene los párrafos separados para mejor legibilidad.
    Retorna el texto traducido completo.
    """
    # Separar párrafos (dos o más saltos de línea)
    paragraphs = re.split(r'\n\s*\n+', text.strip())
    
    translated_paragraphs = []
    for paragraph in paragraphs:
        if not paragraph.strip():
            continue
        
        fragments = fragment_text(paragraph.strip(), max_fragment_size=2500)
        
        if len(fragments) == 1:
            # Párrafo pequeño, traducir directamente
            translated = translate_with_ai(paragraph.strip(), category, source_lang, target_lang)
            translated_paragraphs.append(translated)
        else:
            # Párrafo largo, traducir fragmentos
            translated_fragments = []
            for i, fragment in enumerate(fragments):
                try:
                    translated = translate_with_ai(fragment, category, source_lang, target_lang)
                    translated_fragments.append(translated)
                except Exception as exc:
                    raise Exception(f"Error traduciendo fragmento {i+1}/{len(fragments)}: {exc}")
            translated_paragraphs.append(" ".join(translated_fragments))
    
    # Unir párrafos con doble salto de línea
    return "\n\n".join(translated_paragraphs)

UPLOAD_FOLDER = os.path.join(BASE_DIR, config.UPLOAD_FOLDER)

app = Flask(__name__, template_folder="templates", static_folder="static")
app.config["SECRET_KEY"] = config.SECRET_KEY
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = config.MAX_CONTENT_LENGTH

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

init_db()

def get_session():
    return SessionLocal()


def ensure_schema():
    db_file = os.path.join(BASE_DIR, "corpus.db")
    if not os.path.exists(db_file):
        return
    with engine.begin() as conn:
        result = conn.execute(text("PRAGMA table_info(corpus_entries)"))
        columns = [row[1] for row in result]
        if "direction" not in columns:
            conn.execute(text("ALTER TABLE corpus_entries ADD COLUMN direction VARCHAR(10) DEFAULT 'es-it' NOT NULL"))
        if "document_id" not in columns:
            conn.execute(text("ALTER TABLE corpus_entries ADD COLUMN document_id INTEGER REFERENCES documents(id) ON DELETE SET NULL"))


ensure_schema()


def get_openai_api_key():
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY no configurada en el entorno.")
    return api_key


def has_openai_api_key():
    return has_api_key()


def translate_with_ai(text, category, source_lang="es", target_lang="it"):
    client = get_ai_client()
    source_name = "español" if source_lang == "es" else "italiano"
    target_name = "italiano" if target_lang == "it" else "español"
    prompt = (
        f"Eres un traductor profesional entre español e italiano. "
        f"Traduce el siguiente texto de {source_name} a {target_name} manteniendo el registro y la categoría '{category}'. "
        f"Responde solo con la traducción, sin explicaciones adicionales.\n\n"
        f"Texto en {source_name}:\n{text}\n\nTraducción en {target_name}:"
    )
    response = client.chat.completions.create(
        model=AI_MODEL,
        messages=[
            {"role": "system", "content": "Eres un traductor profesional español-italiano."},
            {"role": "user", "content": prompt},
        ],
        temperature=0.2,
        max_tokens=2000,
    )
    content = response.choices[0].message.content
    if content is None:
        raise ValueError("La IA no devolvió contenido. Verifica el modelo y la configuración.")
    return content.strip()


def enrich_glossary_with_ai(term_es, category):
    client = get_ai_client()
    prompt = (
        f"Eres un traductor y terminólogo profesional. "
        f"Traduce el término español '{term_es}' al italiano con el registro apropiado para la categoría '{category}'. "
        f"Genera también una nota de contexto en español en una sola frase. "
        "Responde en el siguiente formato exacto:\nTermino en italiano: <traducción>\nNota: <nota>"
    )
    response = client.chat.completions.create(
        model=AI_MODEL,
        messages=[
            {"role": "system", "content": "Eres un terminólogo y traductor español-italiano."},
            {"role": "user", "content": prompt},
        ],
        temperature=0.2,
        max_tokens=350,
    )
    content = response.choices[0].message.content
    if content is None:
        raise ValueError("La IA no devolvió contenido. Verifica el modelo y la configuración.")
    text = content.strip()
    term_it = ""
    note = ""
    for line in text.splitlines():
        if line.lower().startswith("termino en italiano:") or line.lower().startswith("término en italiano:"):
            term_it = line.split(":", 1)[1].strip()
        elif line.lower().startswith("nota:"):
            note = line.split(":", 1)[1].strip()
    if not term_it:
        term_it = text
    return term_it, note


def highlight(text, phrase):
    if not phrase:
        return text
    pattern = re.compile(re.escape(phrase), re.IGNORECASE)
    return pattern.sub(lambda m: f"<mark>{m.group(0)}</mark>", text)


@app.route("/")
def index():
    with get_session() as session:
        stats = {
            "entries": session.query(CorpusEntry).count(),
            "terms": session.query(GlossaryItem).count(),
            "documents": session.query(Document).count(),
        }
    return render_template("index.html", stats=stats)


@app.route("/corpus", methods=["GET", "POST"])
def corpus():
    if request.method == "POST":
        es_text = request.form.get("es_text", "").strip()
        it_text = request.form.get("it_text", "").strip()
        category = request.form.get("category", "general").strip()
        direction = request.form.get("direction", "es-it").strip()
        source = request.form.get("source", "manual").strip()
        if direction == "es-it" and not es_text:
            flash("El texto en español es obligatorio para ES→IT.", "error")
        elif direction == "it-es" and not it_text:
            flash("El texto en italiano es obligatorio para IT→ES.", "error")
        else:
            entry = CorpusEntry(
                es_text=es_text if es_text else "",
                it_text=it_text if it_text else "",
                category=category,
                direction=direction,
                source=source,
            )
            with get_session() as session:
                session.add(entry)
                session.commit()
            flash("Entrada añadida al corpus.", "success")
            return redirect(url_for("corpus"))
    with get_session() as session:
        entries = session.query(CorpusEntry).order_by(CorpusEntry.created_at.desc()).all()
    return render_template("corpus.html", entries=entries)


@app.route("/corpus-query")
def corpus_query():
    with get_session() as session:
        entries = session.query(CorpusEntry).order_by(CorpusEntry.created_at.desc()).all()
    return render_template("corpus_query.html", entries=entries)


@app.route("/corpus/<int:entry_id>")
def corpus_entry_detail(entry_id):
    with get_session() as session:
        entry = session.get(CorpusEntry, entry_id)
    if entry is None:
        flash("Entrada no encontrada.", "error")
        return redirect(url_for("corpus_query"))
    return render_template("corpus_entry_detail.html", entry=entry)

@app.route("/corpus-entries")
def corpus_entries_list():
    with get_session() as session:
        entries = session.query(CorpusEntry).order_by(CorpusEntry.created_at.desc()).all()
    return render_template("corpus_entries.html", entries=entries)

@app.route("/corpus/<int:entry_id>/edit")
def edit_corpus_entry(entry_id):
    with get_session() as session:
        entry = session.get(CorpusEntry, entry_id)
    if entry is None:
        flash("Entrada no encontrada.", "error")
        return redirect(url_for("corpus_entries_list"))
    return render_template("corpus_entry_edit.html", entry=entry)

@app.route("/corpus/<int:entry_id>/update", methods=["POST"])
def update_corpus_entry(entry_id):
    es_text = request.form.get("es_text", "").strip()
    it_text = request.form.get("it_text", "").strip()
    category = request.form.get("category", "general").strip()
    direction = request.form.get("direction", "es-it").strip()
    
    with get_session() as session:
        entry = session.get(CorpusEntry, entry_id)
        if entry is None:
            flash("Entrada no encontrada.", "error")
            return redirect(url_for("corpus_entries_list"))
        
        if direction == "es-it" and not es_text:
            flash("El texto en español es obligatorio para ES→IT.", "error")
            return redirect(url_for("edit_corpus_entry", entry_id=entry_id))
        elif direction == "it-es" and not it_text:
            flash("El texto en italiano es obligatorio para IT→ES.", "error")
            return redirect(url_for("edit_corpus_entry", entry_id=entry_id))
        
        entry.es_text = es_text
        entry.it_text = it_text
        entry.category = category
        entry.direction = direction
        session.commit()
    
    flash("Entrada actualizada correctamente.", "success")
    return redirect(url_for("corpus_entries_list"))

@app.route("/corpus/<int:entry_id>/delete", methods=["POST"])
def delete_corpus_entry(entry_id):
    with get_session() as session:
        entry = session.get(CorpusEntry, entry_id)
        if entry is None:
            flash("Entrada no encontrada.", "error")
            return redirect(url_for("corpus_entries_list"))
        
        # Guardar info antes de eliminar
        preview = f"{entry.es_text[:30]}..." if entry.es_text else "Sin texto"
        session.delete(entry)
        session.commit()
    
    flash(f"Entrada eliminada: '{preview}'", "success")
    return redirect(url_for("corpus_entries_list"))


@app.route("/glossary", methods=["GET", "POST"])
def glossary():
    if request.method == "POST":
        term_es = request.form.get("term_es", "").strip()
        term_it = request.form.get("term_it", "").strip()
        category = request.form.get("category", "general").strip()
        note = request.form.get("note", "").strip()
        if not term_es:
            flash("El término en español es obligatorio.", "error")
        else:
            item = GlossaryItem(
                term_es=term_es,
                term_it=term_it,
                category=category,
                note=note,
            )
            with get_session() as session:
                session.add(item)
                session.commit()
            flash("Término añadido al glosario.", "success")
            return redirect(url_for("glossary"))
    with get_session() as session:
        items = session.query(GlossaryItem).order_by(GlossaryItem.created_at.desc()).all()
    return render_template("glossary.html", items=items)


@app.route("/glossary-items")
def glossary_items_list():
    query = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()

    with get_session() as session:
        categories = [
            row[0]
            for row in session.query(GlossaryItem.category)
            .distinct()
            .order_by(GlossaryItem.category.asc())
            .all()
            if row[0]
        ]

        query_stmt = session.query(GlossaryItem)

        if query:
            like_query = f"%{query}%"
            query_stmt = query_stmt.filter(
                or_(
                    GlossaryItem.term_es.ilike(like_query),
                    GlossaryItem.term_it.ilike(like_query),
                    GlossaryItem.note.ilike(like_query),
                )
            )

        if category:
            query_stmt = query_stmt.filter(GlossaryItem.category == category)

        items = query_stmt.order_by(GlossaryItem.created_at.desc()).all()

    return render_template(
        "glossary_items.html",
        items=items,
        query=query,
        category=category,
        categories=categories,
    )


@app.route("/glossary/<int:item_id>/edit")
def edit_glossary_item(item_id):
    with get_session() as session:
        item = session.get(GlossaryItem, item_id)
    if item is None:
        flash("Término no encontrado.", "error")
        return redirect(url_for("glossary_items_list"))
    return render_template("glossary_item_edit.html", item=item)


@app.route("/glossary/<int:item_id>/update", methods=["POST"])
def update_glossary_item(item_id):
    term_es = request.form.get("term_es", "").strip()
    term_it = request.form.get("term_it", "").strip()
    category = request.form.get("category", "general").strip()
    note = request.form.get("note", "").strip()

    with get_session() as session:
        item = session.get(GlossaryItem, item_id)
        if item is None:
            flash("Término no encontrado.", "error")
            return redirect(url_for("glossary_items_list"))

        if not term_es:
            flash("El término en español es obligatorio.", "error")
            return redirect(url_for("edit_glossary_item", item_id=item_id))

        item.term_es = term_es
        item.term_it = term_it
        item.category = category
        item.note = note
        session.commit()

    flash("Término actualizado correctamente.", "success")
    return redirect(url_for("glossary_items_list"))


@app.route("/glossary/<int:item_id>/delete", methods=["POST"])
def delete_glossary_item(item_id):
    with get_session() as session:
        item = session.get(GlossaryItem, item_id)
        if item is None:
            flash("Término no encontrado.", "error")
            return redirect(url_for("glossary_items_list"))

        preview = item.term_es[:40] if item.term_es else "Sin término"
        session.delete(item)
        session.commit()

    flash(f"Término eliminado: '{preview}'", "success")
    return redirect(url_for("glossary_items_list"))


@app.route("/search")
def search():
    query = request.args.get("q", "").strip()
    direction = request.args.get("direction", "es-it")
    category = request.args.get("category", "").strip()
    with_document = request.args.get("with_document", "") in {"1", "true", "on", "yes"}
    selected_entry_id_raw = request.args.get("entry_id", "").strip()
    selected_entry_id = None
    if selected_entry_id_raw.isdigit():
        selected_entry_id = int(selected_entry_id_raw)
    entries = []
    selected_entry = None
    glossary = []
    available_categories = []
    if query:
        with get_session() as session:
            if direction == "es-it":
                base_entries_stmt = select(CorpusEntry).where(CorpusEntry.es_text.ilike(f"%{query}%"))
            else:
                base_entries_stmt = select(CorpusEntry).where(CorpusEntry.it_text.ilike(f"%{query}%"))

            if with_document:
                base_entries_stmt = base_entries_stmt.where(CorpusEntry.document_id.isnot(None))

            category_rows = session.execute(base_entries_stmt).scalars().all()
            available_categories = sorted({row.category for row in category_rows if row.category})

            entries_stmt = base_entries_stmt
            if category:
                entries_stmt = entries_stmt.where(CorpusEntry.category == category)

            glossary_stmt = select(GlossaryItem).where(
                or_(
                    GlossaryItem.term_es.ilike(f"%{query}%"),
                    GlossaryItem.term_it.ilike(f"%{query}%"),
                )
            )

            corpus_rows = session.execute(entries_stmt.order_by(CorpusEntry.created_at.desc())).scalars().all()
            doc_ids = [e.document_id for e in corpus_rows if getattr(e, "document_id", None)]
            documents_map = {}
            if doc_ids:
                for doc in session.query(Document).filter(Document.id.in_(doc_ids)).all():
                    documents_map[doc.id] = doc.filename

            source_labels = {
                "doc+IA": "Documento + IA",
                "doc": "Documento",
                "IA": "IA",
                "manual": "Manual",
            }

            entries = []
            for e in corpus_rows:
                document_name = documents_map.get(getattr(e, "document_id", None))
                if document_name:
                    source_display = f"Documento: {document_name}"
                else:
                    source_display = source_labels.get(e.source, e.source)

                entries.append(
                    {
                        "id": e.id,
                        "es_text": highlight(e.es_text, query),
                        "it_text": highlight(e.it_text, query),
                        "category": e.category,
                        "source": e.source,
                        "source_display": source_display,
                        "document_id": getattr(e, "document_id", None),
                        "document_name": document_name,
                    }
                )

            if entries:
                selected_entry = next((e for e in entries if e["id"] == selected_entry_id), entries[0])

            glossary = [
                {
                    "id": g.id,
                    "term_es": highlight(g.term_es, query),
                    "term_it": highlight(g.term_it, query),
                    "category": g.category,
                    "note": highlight(g.note, query),
                }
                for g in session.execute(glossary_stmt.order_by(GlossaryItem.created_at.desc())).scalars().all()
            ]
    return render_template(
        "search.html",
        query=query,
        direction=direction,
        category=category,
        with_document=with_document,
        available_categories=available_categories,
        entries=entries,
        selected_entry=selected_entry,
        glossary=glossary,
    )


@app.route("/ai/corpus/<int:entry_id>", methods=["POST"])
def translate_corpus(entry_id):
    with get_session() as session:
        entry = session.get(CorpusEntry, entry_id)
        if entry is None:
            flash("Entrada no encontrada.", "error")
            return redirect(url_for("corpus"))
        if not has_openai_api_key():
            flash(f"Clave API no configurada para {AI_PROVIDER}. No se puede traducir con IA.", "error")
            return redirect(url_for("corpus"))
        try:
            if entry.direction == "it-es":
                entry.es_text = translate_with_ai(entry.it_text, entry.category, source_lang="it", target_lang="es")
            else:
                entry.it_text = translate_with_ai(entry.es_text, entry.category, source_lang="es", target_lang="it")
            entry.source = "IA"
            session.commit()
            flash("Traducción generada por IA.", "success")
        except Exception as exc:
            flash(f"Error de IA: {exc}", "error")
    return redirect(url_for("corpus"))


@app.route("/ai/corpus/bulk", methods=["POST"])
def translate_corpus_bulk():
    if not has_openai_api_key():
        flash(f"Clave API no configurada para {AI_PROVIDER}. No se puede traducir con IA.", "error")
        return redirect(url_for("corpus"))
    count = 0
    with get_session() as session:
        entries = session.query(CorpusEntry).all()
        for entry in entries:
            if entry.direction == "es-it" and not entry.it_text:
                entry.it_text = translate_with_ai(entry.es_text, entry.category, source_lang="es", target_lang="it")
                entry.source = "IA"
                count += 1
            elif entry.direction == "it-es" and not entry.es_text:
                entry.es_text = translate_with_ai(entry.it_text, entry.category, source_lang="it", target_lang="es")
                entry.source = "IA"
                count += 1
        session.commit()
    if count:
        flash(f"{count} entradas traducidas con IA.", "success")
    else:
        flash("No hay entradas pendientes de traducción.", "info")
    return redirect(url_for("corpus"))


@app.route("/ai/glossary/<int:item_id>", methods=["POST"])
def enrich_glossary(item_id):
    if not has_openai_api_key():
        flash(f"Clave API no configurada para {AI_PROVIDER}. No se puede enriquecer con IA.", "error")
        return redirect(url_for("glossary"))
    with get_session() as session:
        item = session.get(GlossaryItem, item_id)
        if item is None:
            flash("Término no encontrado.", "error")
            return redirect(url_for("glossary"))
        try:
            term_it, note = enrich_glossary_with_ai(item.term_es, item.category)
            item.term_it = term_it
            if note:
                item.note = note
            session.commit()
            flash("Término enriquecido con IA.", "success")
        except Exception as exc:
            flash(f"Error de IA: {exc}", "error")
    return redirect(url_for("glossary"))


@app.route("/upload", methods=["GET", "POST"])
def upload():
    if request.method == "POST":
        file = request.files.get("document")
        if not file or file.filename == "":
            flash("Selecciona un archivo para subir.", "error")
            return redirect(url_for("upload"))

        filename = file.filename
        safe_name = secure_filename(filename)
        path = os.path.join(app.config["UPLOAD_FOLDER"], safe_name)
        file.save(path)
        try:
            content = extract_text_from_file(path)
        except Exception as exc:
            flash(f"Error al leer el archivo: {exc}", "error")
            return redirect(url_for("upload"))

        document = Document(filename=filename, content=content)
        with get_session() as session:
            session.add(document)
            session.commit()
        flash("Archivo subido y texto extraído correctamente.", "success")
        return redirect(url_for("upload"))

    with get_session() as session:
        docs = session.query(Document).order_by(Document.uploaded_at.desc()).all()
    return render_template("upload.html", docs=docs)


@app.route("/document/<int:document_id>")
def document_detail(document_id):
    with get_session() as session:
        document = session.get(Document, document_id)
        if document is None:
            flash("Documento no encontrado.", "error")
            return redirect(url_for("upload"))
        
        # Buscar traducciones asociadas directamente por document_id
        translations = session.query(CorpusEntry).filter(
            CorpusEntry.document_id == document_id
        ).all()
    
    return render_template("document_detail.html", document=document, translations=translations)

@app.route("/documents")
def documents_list():
    with get_session() as session:
        documents = session.query(Document).order_by(Document.uploaded_at.desc()).all()
        # Agregar conteo de traducciones para cada documento
        for doc in documents:
            doc.translation_count = session.query(CorpusEntry).filter(
                CorpusEntry.document_id == doc.id
            ).count()
    return render_template("documents.html", documents=documents)

@app.route("/document/<int:document_id>/delete", methods=["POST"])
def delete_document(document_id):
    with get_session() as session:
        document = session.get(Document, document_id)
        if document is None:
            flash("Documento no encontrado.", "error")
            return redirect(url_for("documents_list"))
        filename = document.filename
        session.delete(document)
        session.commit()
    flash(f"Documento '{filename}' eliminado correctamente.", "success")
    return redirect(url_for("documents_list"))

@app.route("/document/<int:document_id>/edit")
def edit_document(document_id):
    with get_session() as session:
        document = session.get(Document, document_id)
    if document is None:
        flash("Documento no encontrado.", "error")
        return redirect(url_for("documents_list"))
    return render_template("document_edit.html", document=document)

@app.route("/document/<int:document_id>/update", methods=["POST"])
def update_document(document_id):
    content = request.form.get("content", "").strip()
    with get_session() as session:
        document = session.get(Document, document_id)
        if document is None:
            flash("Documento no encontrado.", "error")
            return redirect(url_for("documents_list"))
        document.content = content
        session.commit()
    flash(f"Documento '{document.filename}' actualizado correctamente.", "success")
    return redirect(url_for("document_detail", document_id=document_id))


@app.route("/document/<int:document_id>/to_corpus", methods=["POST"])
@app.route("/document_to_corpus/<int:document_id>", methods=["POST"])
def document_to_corpus(document_id):
    direction = request.form.get("direction", "es-it").strip()
    category = request.form.get("category", "general").strip()
    target_text = request.form.get("target_text", "").strip()
    with get_session() as session:
        document = session.get(Document, document_id)
        if document is None:
            flash("Documento no encontrado.", "error")
            return redirect(url_for("upload"))

        # Normalizar párrafos: separar por dobles saltos de línea
        content = re.sub(r'\n\s*\n+', '\n\n', document.content.strip())
        
        if direction == "it-es":
            it_text = content
            es_text = target_text
            if not es_text:
                if has_openai_api_key():
                    try:
                        flash("ℹ️ Traduciendo documento con IA...", "info")
                        es_text = translate_large_text(it_text, category, source_lang="it", target_lang="es")
                        flash("✓ Traducción completada. Guardando en corpus...", "info")
                        source = "doc+IA"
                    except Exception as exc:
                        flash(f"Error de IA al traducir el documento: {exc}", "error")
                        return redirect(url_for("document_detail", document_id=document_id))
                else:
                    flash(f"Clave API no configurada para {AI_PROVIDER}. Guardando sin traducción IA.", "warning")
                    source = "doc"
        else:
            es_text = content
            it_text = target_text
            if not it_text:
                if has_openai_api_key():
                    try:
                        flash("ℹ️ Traduciendo documento con IA...", "info")
                        it_text = translate_large_text(es_text, category, source_lang="es", target_lang="it")
                        flash("✓ Traducción completada. Guardando en corpus...", "info")
                        source = "doc+IA"
                    except Exception as exc:
                        flash(f"Error de IA al traducir el documento: {exc}", "error")
                        return redirect(url_for("document_detail", document_id=document_id))
                else:
                    flash(f"Clave API no configurada para {AI_PROVIDER}. Guardando sin traducción IA.", "warning")
                    source = "doc"

        entry = CorpusEntry(
            es_text=es_text,
            it_text=it_text,
            category=category,
            direction=direction,
            source=source,
            document_id=document_id,
        )
        session.add(entry)
        session.commit()

    flash("✓ Documento añadido al corpus exitosamente.", "success")
    return redirect(url_for("corpus"))


if __name__ == "__main__":
    app.run(debug=config.DEBUG, port=config.PORT)
