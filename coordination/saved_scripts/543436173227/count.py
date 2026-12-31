import sys,re
en=["“Have you done your homework?” You've asked it three times tonight. And it may be the wrong question.",
"Researchers pulled together twenty-eight studies on parents and homework. Controlling homework had almost no link to how well children did. Neither did helping with the content.",
"One thing did have a link. Parents who listened to the child's own ideas, and backed the child's own plan.",
"So tonight, try this instead. “What's your plan? Maths first, or reading first?” Let them choose. Then stay close, and let them begin.",
"There's a second question, for the dinner table. “What did you do at school today?”",
"In the latest PISA tests, students whose family asked that at least once a week scored about thirty-five points higher in science. That's after allowing for how well-off the family is.",
"It doesn't prove the question caused the marks. But it takes one minute.",
"So tonight, don't ask if it's done. Ask how they want to begin."]
ur=["”ہوم ورک کر لیا؟“ آج شام آپ یہ تین بار پوچھ چکے ہیں۔ اور شاید یہ سوال ہی غلط ہے۔",
"محققین نے والدین اور ہوم ورک پر اٹھائیس تحقیقات کو ملا کر دیکھا۔ ہوم ورک پر سختی اور کنٹرول کا بچوں کے نتائج سے تقریباً کوئی تعلق نہیں نکلا۔ سبق میں مدد کرنے کا بھی نہیں۔",
"تعلق نکلا تو صرف ایک بات کا۔ جب والدین نے بچے کی اپنی رائے سنی، اور اس کے اپنے طریقے کا ساتھ دیا۔",
"تو آج یہ آزما کر دیکھیں۔ ”پہلے کیا کرنا ہے، ریاضی یا اردو؟“ فیصلہ بچے کو کرنے دیں۔ آپ بس پاس بیٹھیں، اور شروع اسے کرنے دیں۔",
"دوسرا سوال کھانے کے وقت کا ہے۔ ”آج اسکول میں کیا کیا؟“",
"پیسا نام کے عالمی امتحان میں، جن طلبہ کے گھر والے ہفتے میں کم از کم ایک بار یہ پوچھتے تھے، ان کے سائنس میں تقریباً پینتیس پوائنٹ زیادہ آئے۔ اور یہ فرق گھر کے مالی حالات کا حساب رکھنے کے بعد بھی رہا۔",
"اس سے یہ ثابت نہیں ہوتا کہ نمبر اسی سوال سے بڑھے۔ لیکن اس میں لگتا صرف ایک منٹ ہے۔",
"تو آج یہ نہ پوچھیں کہ ہوم ورک ہوا یا نہیں۔ یہ پوچھیں کہ شروع کہاں سے کرنا ہے۔"]
mk=["From the street, your solar panels look fine. Now go up on the roof, and run one finger across the glass.",
"In a Lahore study, winter dust cost tilted panels around zero point eight percent a day. The researchers worked out the best cleaning schedule. About once a week.",
"Every week. On a roof. With a bucket.",
"Or send us one WhatsApp message. We clean rooftop panels anywhere in Lahore, and we send you a photo before and after.",
"Message us today, and see what your panels look like clean."]
for n,x in(("en",en),("ur",ur),("mk",mk)):
    t=" ".join(x);print(n,len(t),"chars",round(len(t)/16,1),"s at 16/s;",round(len(t)/12,1),"s at 12/s")
def c(m,i,o): 
    p={"sol":(2,10),"luna":(.1,.5),"gem":(1.5,7.5),"top":(4,20)}[m]; return (i*p[0]+o*p[1])/1000
for w in("sol","top"):
    one=c(w,1.5,1)+.06+c("luna",98,6)+c(w,6,3)+c(w,7,4)+2*c("gem",7,3)+1.5*c(w,6,3)
    three=c(w,1.5,1)+.08+c("luna",130,9)+c(w,7,3.5)+c(w,10,9)+2*c("gem",10,7)+1.5*c(w,9,7)
    print(w,"1min",round(one,2),"3min",round(three,2),"per min",round(three/3,2))
