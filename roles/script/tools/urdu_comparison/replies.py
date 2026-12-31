"""Made-up replies for the free rehearsal. Every text here is a stand-in and says nothing about the real models."""
import json
import httpx
from tests import test_real_scripts_eval as evaluation
from tests import test_script_stage_connected as connected

SPOKEN = [
    ('یہ پرانا گھڑا دیکھیے، جو باورچی خانے کے کونے میں رکھا ہے۔', []),
    ('اس میں کبھی کسی نے برف نہیں ڈالی، پھر بھی اس کا پانی ٹھنڈا ہے۔', []),
    ('بات یہ ہے کہ مٹی کے گھڑے میں بہت باریک سوراخ ہوتے ہیں۔', ['w1']),
    ('پانی ان سے آہستہ آہستہ باہر آتا ہے، اور ہوا میں اڑ جاتا ہے۔', ['w1']),
    ('پانچ گھنٹے بعد اندر کا پانی باہر کی ہوا سے 9 درجے ٹھنڈا تھا۔', ['w2']),
    ('مگر چمکیلے روغن والا گھڑا پانی کو بالکل ٹھنڈا نہیں کرتا۔', ['w3']),
    ('روغن ان سوراخوں کو بند کر دیتا ہے، اور پانی اندر ہی رہتا ہے۔', ['w3']),
    ('اس لیے گھڑا خریدنے سے پہلے اسے ہاتھ لگا کر دیکھیں۔', []),
    ('آپ کے گھر میں کون سا گھڑا رکھا ہے؟', []),
]
OLD = ('مٹی کے گھڑے میں باریک سوراخ موجود ہوتے ہیں جن کے ذریعے پانی بتدریج خارج ہوتا رہتا ہے اور درجہ حرارت میں کمی واقع ہوتی ہے۔ '
       'مرطوب ہوا میں یہ اثر کمزور ہوتا ہے، جبکہ روغنی گھڑا پانی کو ٹھنڈا کرنے کی صلاحیت نہیں رکھتا۔ ')


def spend_record(shared) -> None:
    assert 'rehearsal_' in str(shared.SPEND_DB_PATH)
    shared.init(by='rehearsal')


class Service:
    def __init__(self) -> None:
        self.count = self.pages = 0
        connected.SPOKEN = SPOKEN
        evaluation.OLD_TEXT = OLD

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.answer)

    def answer(self, request: httpx.Request) -> httpx.Response:
        if request.method == 'GET':
            self.pages += 1
            return evaluation._service(request)
        self.count += 1
        body = json.loads(request.content)
        if any(str(m.get('content', '')).startswith('The script of a video is finished') for m in body.get('messages', [])):
            note = {'sentences': [{'id': 's03', 'things': ['clay pot'], 'place': 'kitchen'}]}
            return httpx.Response(200, json={'model': body['model'], 'choices': [{'message': {'content': json.dumps(note)}}], 'usage': {'cost': 0.004}})
        return evaluation._service(request)
