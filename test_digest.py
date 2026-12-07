import copy
import unittest
from unittest.mock import patch
from datetime import datetime, timezone
import digest as d

class DigestTests(unittest.TestCase):
    def setUp(self):
        self.items = [{'id': 'a', 'url': 'https://example.com/a'}]
        self.data = {'news': [{'id': 'a', 'headline': 'Title', 'summary': 'Summary'}],
                     'releases': [], 'repos': [], 'insight': None, 'tip': ''}

    def test_unknown_source_rejected(self):
        self.data['news'][0]['id'] = 'invented'
        with self.assertRaises(ValueError):
            d.validate(self.data, self.items, [], [])

    def test_generated_link_rejected(self):
        self.data['news'][0]['summary'] = 'Read https://fake.example'
        with self.assertRaises(ValueError):
            d.validate(self.data, self.items, [], [])

    def test_repeat_insight_removed(self):
        self.data['insight'] = {'id': 'a', 'topic': 'retrieval', 'explanation': 'Use retrieval.'}
        r = d.validate(self.data, self.items, [], [{'id': 'old', 'topic': 'retrieval'}])
        self.assertIsNone(r['insight'])

    def test_duplicate_news_release_rejected(self):
        self.data['releases'] = copy.deepcopy(self.data['news'])
        with self.assertRaises(ValueError):
            d.validate(self.data, self.items, [], [])

    def test_safe_urls(self):
        self.assertEqual(d.canonical('https://example.com/a?utm_source=x&id=2'), 'https://example.com/a?id=2')
        with self.assertRaises(ValueError):
            d.canonical('javascript:alert(1)')

    def test_worst_normal_digest_fits_three_messages(self):
        items = [{'id': str(i), 'url': 'https://example.com/' + 'a' * 80 + str(i)} for i in range(11)]
        repos = [{'id': f'owner/repo{i}', 'url': f'https://github.com/owner/repo{i}',
                  'stars': 999999, 'language': 'Python', 'evidence': '500 stars today'} for i in range(10)]
        data = {'news': [{'id': str(i), 'headline': 'h' * 65, 'summary': 's' * 130} for i in range(7)],
                'releases': [{'id': str(i), 'headline': 'h' * 65, 'summary': 's' * 130} for i in range(7, 11)],
                'repos': [{'id': e['id'], 'summary': 's' * 100} for e in repos],
                'insight': {'id': '0', 'topic': 'new', 'explanation': 'e' * 350}, 'tip': 't' * 120}
        msgs = d.render(data, items, repos, 'Trending', datetime.now(timezone.utc), [])
        self.assertLessEqual(len(msgs), 3)
        self.assertTrue(all(len(m) < 3500 for m in msgs))
        self.assertTrue(all(e['url'] in '\n'.join(msgs) for e in repos))

    @patch('digest.time.sleep')
    @patch('digest.save')
    def test_delivery_resume(self, save, sleep):
        run = {'messages': ['one', 'two'], 'accepted': ['whatsapp:0'], 'channel': 'whatsapp'}
        with patch('digest.send') as send:
            d.deliver(run, {'insights': []})
            send.assert_called_once_with('whatsapp', 'two')
        self.assertTrue(run['done'])

    @patch('digest.time.sleep')
    @patch('digest.save')
    def test_whatsapp_fallback(self, save, sleep):
        run = {'messages': ['one', 'two'], 'accepted': []}
        with patch.dict('os.environ', {'TELEGRAM_BOT_TOKEN': 'dummy', 'DELIVERY': 'whatsapp'}):
            with patch('digest.send', side_effect=[RuntimeError('offline'), None, None]) as send:
                d.deliver(run, {'insights': []})
                self.assertEqual([c.args[0] for c in send.call_args_list], ['whatsapp', 'telegram', 'telegram'])
        self.assertTrue(run['done'])

if __name__ == '__main__':
    unittest.main()
