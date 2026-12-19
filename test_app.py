"""Synthetic software tests only. Run with python -m unittest -v in this directory."""
import unittest

from app import History, Opening, SIGNS, QUESTIONS, step, suggest


def run(story, *replies, **extra):
    return step(History(story=story, replies=[dict(key=k,text=v) for k,v in replies], **extra))


class FlowTests(unittest.TestCase):
    def test_same_concern_across_scripts(self):
        for text,onset in [
            ("I have had a headache since yesterday.", "since yesterday"),
            ("मुझे कल से सिर में दर्द हो रहा है।", "kal se"),
            ("Mujhe kal se sir mein dard ho raha hai.", "kal se"),
            ("मुझे कल रात से सिर में दर्द हो रहा है।", "kal raat se"),
        ]:
            result = run(text)
            self.assertEqual(result["topic_ids"], ["headache"])
            self.assertEqual(result["key"], "eyes")
            self.assertEqual(result["onset"], onset)
            self.assertEqual(result["observations"][0]["original"], text)
        weak = run("I have been feeling weak since this morning.")
        self.assertEqual(weak["topic_ids"], ["anaemia"])
        self.assertEqual(weak["onset"], "since this morning")

    def test_nausea_is_not_confirmed_vomiting(self):
        for text in ("Ulti jaisa lag raha hai.", "Mujhe ulti jaisa feel ho raha hai.",
                     "मुझे उल्टी जैसा लग रहा है।", "I feel like throwing up.",
                     "I feel nauseous but I have not vomited."):
            result = run(text)
            self.assertEqual(result["topic_ids"], ["sick"], text)
            self.assertEqual(result["warnings"], [], text)
            self.assertEqual(result["key"], "abd")
        self.assertIn("vomit", run("I feel nauseous but I have not vomited.")["denied"])
        for text in ("उल्टी हो रही है", "Ulti jaisa laga lekin ab baar baar ulti ho rahi hai",
                     "I felt nauseous and I vomited twice", "severe nausea"):
            self.assertIn("vomit", run(text)["warnings"], text)

    def test_hindi_negation_and_urgency(self):
        for text in ("मुझे बुखार नहीं है लेकिन सिर दर्द है।","Mujhe bukhar nahi hai lekin sar dard hai."):
            result = run(text)
            self.assertEqual(result["topic_ids"], ["headache"])
            self.assertEqual(result["denied"], ["temp"])
            self.assertEqual(result["warnings"], [])
        self.assertIn("faint",run("मुझे चक्कर नहीं आ रहे हैं")["denied"])
        for text,flag in [("मुझे साँस नहीं आ रही है।","breath"),
                          ("मेरा तापमान ३८ डिग्री सेल्सियस है","temp"),
                          ("बीपी १६०/९० है", "pressure"),
                          ("Kal se sar dard hai aur aaj badh gaya hai.", "head"),
                          ("कल से सिर दर्द है और आज बढ़ गया है।", "head")]:
            self.assertIn(flag,run(text)["warnings"],text)
        self.assertTrue(run("तापमान ३९ है")["uncertain"])

    def test_contextual_details_and_associated_symptoms(self):
        result = run("मुझे २ दिन से दिन में तीन बार हल्का सिर दर्द है और मतली है।")
        self.assertEqual(result["topic_ids"], ["headache","sick"])
        headache = next(m for m in result["mentions"] if m["id"]=="headache")
        self.assertEqual(headache["duration"], "2 din se")
        self.assertEqual(headache["frequency"], "teen baar")
        self.assertEqual(headache["severity"], "mild")
        self.assertNotIn("severe",headache["modifiers"])
        self.assertEqual(run("No fever yesterday but a headache")["onset"], "")

    def test_mixed_language_conversation(self):
        self.assertTrue(all(q["prompt_hi"] for q in QUESTIONS.values()))
        result = run("सिर दर्द",language="hi")
        self.assertIn("नज़र",result["prompt"])
        self.assertEqual(result["key"],"eyes")
        self.assertEqual(run("सिर दर्द",("eyes","नहीं।"))["key"],"head")
        self.assertEqual(run("सिर दर्द",("eyes","हाँ"))["status"],"urgent")
        self.assertTrue(run("सिर दर्द",("eyes","पता नहीं"))["uncertain"])
        result = run("सिर दर्द",("eyes","नहीं, लेकिन कमज़ोरी और मतली है"))
        self.assertEqual(result["topic_ids"], ["anaemia","headache","sick"])
        self.assertIn("eyes",result["answered"])
        self.assertIn("chest",run("headache",("eyes","नहीं, लेकिन सीने में दर्द है"))["warnings"])

    def test_each_guide_cue(self):
        for key,row in SIGNS.items():
            for cue in row['cues']:
                with self.subTest(key=key, cue=cue):
                    result = run(cue)
                    self.assertIn(key, [m['id'] for m in result['mentions'] if m['polarity']!='denied'])
                    if row['level']=='now':
                        self.assertEqual(result['status'],'urgent')
                        self.assertIn(key,result['warnings'])

    def test_negation_scope(self):
        for text in ['Mujhe bukhaar nahi hai, par sar dard hai.', 'No fever or chills, just a headache',
                     'Fever nahi hai lekin kal se sar mein dard hai', 'I have no fever but my head hurts']:
            result = suggest(Opening(story=text))
            self.assertIn('temp',result['denied'])
            self.assertEqual(result['topics'],['Headache'])
            self.assertFalse(result['possible_warning'])
        self.assertEqual(run('Mujhe saans nahi aa rahi hai')['status'],'urgent')
        self.assertEqual(run('No fever yesterday but fever today')['status'],'urgent')

    def test_time_and_spelling(self):
        result=run('Kal raat se sar mein halka dard hai')
        self.assertEqual(result['onset'].lower(),'kal raat se')
        self.assertEqual(result['key'],'eyes')
        self.assertEqual(run('a headach since yesterday')['mentions'][0]['method'],'spelling')

    def test_first_turn_interrupt(self):
        for story in ['Headache and blurred vision','Kal se sar dard hai aur aaj badh gaya hai',
                      'Kal raat se mere sar mein bahut tez dard hai','No fever but severe chest pain',
                      'My head hurts more than yesterday','My wife cannot breathe']:
            self.assertEqual(run(story)['status'],'urgent',story)

    def test_followup_interrupts(self):
        for reply in ['Haan', 'No, but I have chest pain','Nahi, lekin ab dhundhla dikh raha hai',
                      'My temperature is 38 C', 'Ab dard badh gaya hai']:
            result = run('Mere sar mein dard hai',('eyes',reply))
            self.assertEqual(result['status'],'urgent',reply)
            self.assertIn(reply,result['history'].values())

    def test_no_repeat(self):
        text = 'My head hurts since yesterday and I have swelling'
        replies = []
        for _ in range(25):
            result=run(text,*replies)
            if 'key' not in result:
                break
            self.assertNotIn(result['key'],dict(replies))
            self.assertNotEqual(result['key'],'started')
            replies.append((result['key'],'No'))
        self.assertIn('eyes',dict(replies))
        self.assertEqual(result['status'],'review')
        self.assertNotEqual(run('No vision changes but a headache')['key'],'eyes')

    def test_each_question(self):
        for key in QUESTIONS:
            self.assertEqual(run('headache',(key,'Yes'))['status'],'urgent')
        self.assertEqual(run('headache',('eyes','Not sure'))['status'],'review')
        self.assertEqual(run('headache',('eyes','Nahi'))['key'],'head')

    def test_unknown_and_numbers(self):
        for text in ['I feel strange','37.9 C','100.3 F','120/80','Temperature 39']:
            self.assertEqual(run(text)['status'],'review',text)
        for text in ['38°C','100.4 F','BP 160/80','BP 130 over 110']:
            self.assertEqual(run(text)['status'],'urgent',text)
        self.assertTrue(run('Temperature 39')['uncertain'])

    def test_version_one_fields(self):
        self.assertEqual(run('Headache',answers={'Vision':'Yes'})['status'],'urgent')
        self.assertEqual(run('Headache',additional='I fainted')['status'],'urgent')
        self.assertEqual(run('feeling warm',answers={'Reported reading and unit':'102 F'})['status'],'urgent')
