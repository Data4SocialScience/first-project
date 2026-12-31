# (urdu, english, source key)
S=[
("کیا کوئی کمپیوٹر آپ کا ایکسرے پڑھ سکتا ہے؟","Can a computer read your X-ray?",None),
("جی ہاں۔ کراچی میں مصنوعی ذہانت سینے کے ایکسرے دیکھ کر بتاتی ہے کہ کس مریض میں ٹی بی کا شک ہے۔","Yes. In Karachi, artificial intelligence looks at chest X-rays and says which patient may have TB.","tb"),
("بھارت میں ایک کسان کے آم کے پودے بیمار ہو گئے۔ اس نے فون سے تصویر بھیجی، اور چند سیکنڈ میں ایک ایپ نے علاج بتا دیا۔","In India, a farmer's mango plants fell ill. He sent a photo from his phone, and within seconds an app told him the cure.","mango"),
("نائجیریا میں طلبہ نے چھ ہفتے مصنوعی ذہانت سے انگریزی سیکھی، اور امتحان میں اپنے ساتھیوں سے آگے نکل گئے۔","In Nigeria, students learned English with artificial intelligence for six weeks, and did better in the test than their classmates.","nigeria"),
("مگر مشین غلط بات بھی سیکھ لیتی ہے۔ ایک بڑی امریکی کمپنی نے نوکری کی درخواستیں چھانٹنے کا پروگرام بنایا۔ اس نے پرانی درخواستوں سے سیکھا، جو زیادہ تر مردوں کی تھیں، اور عورتوں کو نیچے کرنے لگا۔","But the machine also learns wrong things. A big American company built a program to sort job applications. It learned from old applications, mostly from men, and began to rank women lower.","amazon"),
("اور جس کے پاس فون ہی نہیں، وہ پیچھے رہ سکتا ہے۔ پاکستان میں سو میں سے ترانوے مردوں کے پاس موبائل ہے، مگر عورتوں میں صرف اڑسٹھ کے پاس۔","And whoever has no phone can be left behind. In Pakistan 93 of 100 men own a mobile phone, but only 68 of 100 women.","gsma"),
("تو مصنوعی ذہانت کام کی چیز ہے۔ اب دیکھیے کہ آپ کے گھر میں یہ کس کس تک پہنچتی ہے۔","So artificial intelligence is useful. Now look at whom it reaches in your own home.",None),
]
if __name__=='__main__':
    import sys; sys.path.insert(0,'E:/content-engine/work/script/src')
    t=[u for u,_,_ in S]; print(len(' '.join(t)),'characters',len(' '.join(t).split()),'words'); print([len(x) for x in t])
    from vp.scripting.spoken import spoken_counts; print(spoken_counts(t,'ur'))
    import json; old=json.load(open('E:/content-engine/coordination/roles/visuals/scripts/subject_proof/ai_scenes.json',encoding='utf-8'))
    o=list(dict.fromkeys(s['sentence'] for s in old)); print(len(' '.join(o)),len(' '.join(o).split()),spoken_counts(o,'ur')); print(old[0])
