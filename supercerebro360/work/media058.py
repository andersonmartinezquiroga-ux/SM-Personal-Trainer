"""WORK lab. Versioned OOXML outputs from text and a synthetic audiovisual diagnostic.

Requires python-docx, python-pptx and openpyxl for office outputs.
No untrusted files, arbitrary filters, network or shell inputs. Pass a new
absolute folder beneath a trusted private lab workspace for each run.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

from document_tool import validate_document


def _publish(folder, generate):
    out = Path(folder)
    if not out.is_absolute() or out.resolve() != out or out.is_symlink():
        raise ValueError('absolute lab path required')
    if out.exists():
        raise FileExistsError(out)
    with tempfile.TemporaryDirectory(dir=out.parent) as stage:
        data = Path(stage) / 'artifacts'
        data.mkdir(mode=0o700)
        details = generate(data)
        manifest = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in sorted(data.iterdir())}
        result = {'verified': details, 'sha256': manifest}
        (data / 'manifest.json').write_text(json.dumps(result, sort_keys=True), 'utf-8')
        os.rename(data, out)
        return result


def office(folder, title, body, revised_body):
    """Create and re-open the originals, edit their content, save separate revisions."""
    from docx import Document
    from openpyxl import Workbook, load_workbook
    from pptx import Presentation
    from pptx.util import Pt

    title, body = validate_document(title, body)
    _, revision = validate_document(title, revised_body)
    if max(len(title), len(body), len(revision)) > 240 or len(title) > 48:
        raise ValueError('compact slide limit')
    if any('\t' in s or s.count('\n') > 4 for s in (body, revision)):
        raise ValueError('compact slide lines')
    if body == revision:
        raise ValueError('revision identical')

    def produce(root):
        doc = Document()
        doc.add_heading(title, level=1)
        doc.add_paragraph(body)
        book = Workbook()
        slide_deck = Presentation()
        slide = slide_deck.slides.add_slide(slide_deck.slide_layouts[1])
        slide.shapes.title.text = title
        for version, text in enumerate((body, revision), 1):
            stem = root / ('v%d' % version)
            doc.paragraphs[1].text = text
            for addr, value in (('A1', title), ('A2', text)):
                cell = book.active[addr]
                cell.value = value
                cell.data_type = 's'  # Data only, even for inputs beginning with '='.
            frame = slide_deck.slides[0].placeholders[1].text_frame
            frame.text = text
            for paragraph in frame.paragraphs:
                paragraph.font.size = Pt(18)
            doc.save(stem.with_suffix('.docx'))
            book.save(stem.with_suffix('.xlsx'))
            book.close()
            slide_deck.save(stem.with_suffix('.pptx'))
            doc = Document(stem.with_suffix('.docx'))
            book = load_workbook(stem.with_suffix('.xlsx'))
            slide_deck = Presentation(stem.with_suffix('.pptx'))
            slide = slide_deck.slides[0]
            expected = [title, text]
            if ([p.text for p in doc.paragraphs] != expected
                    or [slide.shapes.title.text, slide.placeholders[1].text] != expected
                    or [book.active[a].value for a in ('A1','A2')] != expected
                    or any(book.active[a].data_type != 's' for a in ('A1','A2'))):
                raise RuntimeError('office roundtrip failed')
        book.close()
        return {'versions': 2, 'formats': ['docx','xlsx','pptx']}

    return _publish(folder, produce)


def diagnostic(folder):
    """Offline one-second synthetic calibration clip, extraction, decoding and OCR."""
    def produce(root):
        def run(*args):
            return subprocess.run(args, cwd=root, check=True, timeout=15,
                                  stdin=subprocess.DEVNULL, capture_output=True,
                                  text=True, env={'PATH':'/usr/bin:/bin',
                                                 'OMP_THREAD_LIMIT':'1'}).stdout

        ff = ('ffmpeg', '-nostdin', '-v', 'error', '-n')
        src = ('color=c=white:s=640x200:d=1:r=10,drawtext=text=LABTEST:'
               'fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:'
               'fontcolor=black:fontsize=90:x=60:y=50')
        run(*ff, '-f','lavfi','-i',src,'-f','lavfi','-i',
            'sine=frequency=440:duration=1:sample_rate=16000',
            '-c:v','libx264','-threads','1','-c:a','aac','clip.mp4')
        run(*ff,'-i','clip.mp4','-frames:v','1','-threads','1','frame.png',
            '-vn','-c:a','pcm_s16le','tone.wav')
        info = json.loads(run('ffprobe','-v','error','-show_streams',
                              '-of','json','clip.mp4'))
        codecs = sorted(s['codec_name'] for s in info['streams'])
        label = run('tesseract','frame.png','stdout','--psm','7').strip()
        import wave
        with wave.open(str(root/'tone.wav')) as audio:
            samples = audio.getnframes()
            rate = audio.getframerate()
        if (codecs != ['aac', 'h264'] or label != 'LABTEST'
                or rate != 16000 or not 16000 <= samples <= 17408):
            raise RuntimeError('unexpected clip, audio or OCR')
        return {'codecs': codecs, 'ocr': label, 'samples': samples, 'rate': rate}

    return _publish(folder, produce)
