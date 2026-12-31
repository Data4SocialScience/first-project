import sys
def ass(font,size,name,tag):
    words="بچوں کو ہوم ورک کی عادت ڈالیں".split()
    line=" ".join("{\\%s60}%s"%(tag,w) for w in words)
    open(name,"w",encoding="utf-8").write(f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font},{size},&H0000FFFF,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,3,0,2,60,60,400,-1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:05.00,Cap,,0,0,0,,{line}
""")
ass("Noto Nastaliq Urdu",220,"cur220.ass","k")
ass("Noto Nastaliq Urdu",110,"n110.ass","k")
ass("Noto Naskh Arabic",110,"k110.ass","k")
