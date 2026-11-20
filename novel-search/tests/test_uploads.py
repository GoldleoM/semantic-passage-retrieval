"""Check book imports and their saved text and indexes in development mode."""
import tempfile
import unittest
from pathlib import Path

from ebooklib import epub
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject

from app import encoder, encoder_lock
from development.uploads import Library, ROOT
from development.ingestion import read_book, chunk_sections


class UploadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(dir=ROOT / 'data')
        cls.folder = Path(cls.tmp.name)
        cls.library = Library(encoder, encoder_lock, cls.folder / 'indexes')
        cls.sample = cls.library.import_book(ROOT / 'sample' / 'the-lantern-archive.txt', demo=True)
        other = cls.folder / 'ocean.txt'
        other.write_text('Chapter 1: Deep Water\n\nThe marine biologist descended into the ocean in a yellow submarine. '
                         'She collected coral samples near a volcanic vent and photographed the strange deep sea fish. '
                         'Her laboratory was aboard a research ship far from the nearest harbour.', encoding='utf-8')
        cls.other = cls.library.import_book(other)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_restart_and_duplicate_import(self):
        reloaded = Library(encoder, encoder_lock, self.folder / 'indexes')
        self.assertEqual(len(reloaded.list_books()), 2)
        self.assertFalse(reloaded.load_errors)
        duplicate = reloaded.import_book(ROOT / 'sample' / 'the-lantern-archive.txt', demo=True)
        self.assertEqual(duplicate['id'], self.sample['id'])
        book = reloaded.books[duplicate['id']]
        self.assertEqual(book['flat'].ntotal, len(book['chunks']))
        self.assertEqual(book['hnsw'].ntotal, len(book['chunks']))

    def test_long_text_chunking_preserves_offsets_and_token_budget(self):
        text = ('Mira examined the brass telescope and copied its strange markings into a notebook. ' * 140).strip()
        tokenizer = encoder.tokenizer
        sections = [{'label': 'Long chapter', 'text': text}]
        chunks = chunk_sections(sections, tokenizer)
        self.assertGreater(len(chunks), 3)
        self.assertEqual(chunks[0]['start'], 0)
        self.assertEqual(chunks[-1]['end'], len(text))
        for i, chunk in enumerate(chunks):
            self.assertEqual(chunk['text'], text[chunk['start']:chunk['end']])
            self.assertLessEqual(len(tokenizer.encode(chunk['text'])), 256)
            if i:
                self.assertLess(chunk['start'], chunks[i-1]['end'])

    def test_epub_spine_and_title(self):
        book = epub.EpubBook()
        book.set_identifier('integration-fixture')
        book.set_title('An EPUB Test')
        book.set_language('en')
        first = epub.EpubHtml(title='One', file_name='one.xhtml', lang='en')
        first.content = '<h1>First chapter</h1><p>' + 'A traveller arrived at the mountain inn. ' * 5 + '</p>'
        second = epub.EpubHtml(title='Two', file_name='two.xhtml', lang='en')
        second.content = '<h1>Second chapter</h1><p>' + 'The traveller departed at sunrise. ' * 5 + '</p>'
        book.add_item(second)
        book.add_item(first)
        book.add_item(epub.EpubNcx())
        book.add_item(epub.EpubNav())
        book.spine = [first, second]
        path = self.folder / 'fixture.epub'
        epub.write_epub(str(path), book)
        title, _, sections = read_book(path)
        self.assertEqual(title, 'An EPUB Test')
        self.assertEqual([s['label'] for s in sections], ['First chapter', 'Second chapter'])

    def test_pdf_text_and_page_reference(self):
        writer = PdfWriter()
        page = writer.add_blank_page(width=600, height=800)
        font = DictionaryObject({NameObject('/Type'): NameObject('/Font'),
            NameObject('/Subtype'): NameObject('/Type1'), NameObject('/BaseFont'): NameObject('/Helvetica')})
        page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({NameObject('/F1'): font})})
        stream = DecodedStreamObject()
        stream.set_data(b'BT /F1 12 Tf 40 700 Td (Mira visited the library and discovered a map hidden in an old cabinet beside the window overlooking the harbour.) Tj ET')
        page[NameObject('/Contents')] = writer._add_object(stream)
        path = self.folder / 'fixture.pdf'
        with path.open('wb') as output:
            writer.write(output)
        _, _, sections = read_book(path)
        self.assertEqual(sections[0]['label'], 'PDF page 1')
        self.assertIn('Mira visited the library', sections[0]['text'])

if __name__ == '__main__':
    unittest.main(verbosity=2)
