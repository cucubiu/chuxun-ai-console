import sys, time
sys.path.insert(0, r"D:\AI\console")
import imagegen
t0=time.time(); print("alive:", imagegen.comfy_alive(2), round(time.time()-t0,1))
t0=time.time(); print("zimage:", imagegen.pick_zimage(), round(time.time()-t0,1))
t0=time.time(); print("ckpt:", imagegen.pick_checkpoint(), round(time.time()-t0,1))
t0=time.time(); imagegen.comfy_free(); print("free:", round(time.time()-t0,1))
