"""Head and neck from the film, coat, shoulders and wall from the photo itself."""
import subprocess, sys, cv2, numpy as np
photo, film, wav, out, S = sys.argv[1:]
P=cv2.imread(photo).astype(np.float32)
zone=np.array([(590,0),(1310,0),(1310,560),(1190,655),(1112,668),(1085,700),(1030,775),(985,800),(925,775),(868,705),(842,672),(730,655),(590,560)])
m=np.zeros(P.shape[:2],np.uint8); cv2.fillPoly(m,[zone],255); a=(cv2.GaussianBlur(m,(0,0),9).astype(np.float32)/255)[...,None]
v=P.copy(); cv2.polylines(v,[zone],True,(0,255,255),3); cv2.imwrite(S+'/zone.jpg',cv2.resize(v,(1200,675)))
c=cv2.VideoCapture(film); w=subprocess.Popen(['ffmpeg','-y','-v','error','-f','rawvideo','-pix_fmt','bgr24','-s','1920x1080','-r','25','-i','-','-i',wav,'-map','0:v','-map','1:a','-vf','scale=out_color_matrix=bt709:out_range=tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:v','libx264','-crf','14','-preset','veryfast','-pix_fmt','yuv420p','-threads','4','-c:a','aac','-b:a','192k',out],stdin=subprocess.PIPE)
t=[]
for i in range(514):
    x=c.read()[1]; y=np.clip(x*a+P*(1-a),0,255).astype(np.uint8); w.stdin.write(y.tobytes())
    if i%64==5: t.append(np.hstack([x[560:900,640:1320],y[560:900,640:1320]]))
w.stdin.close(); w.wait(); cv2.imwrite(S+'/still.jpg',np.vstack([np.hstack(t[k:k+2]) for k in range(0,8,2)]))
