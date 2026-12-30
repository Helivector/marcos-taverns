import os, asyncio, json, urllib.request, subprocess, time, struct
from livekit import rtc

TOKEN=os.environ["TAVERNS_BOT_TOKEN"]; GEMINI=os.environ.get("GEMINI_API_KEY","")
TAVERN="25d148e5-9fa7-4fcc-bfa6-af7740aa6155"; CHANNEL="01ecc8fa-9675-43f1-bfcb-73fdaff74285"
API="https://api.tav.gg/api/v1"

def join():
    req=urllib.request.Request(f"{API}/bots/@me/taverns/{TAVERN}/voice/{CHANNEL}/join",data=b'{}',method='POST',
        headers={'Content-Type':'application/json','Authorization':'Bot '+TOKEN})
    with urllib.request.urlopen(req,timeout=30) as r: return json.load(r)

def gemini(prompt):
    body=json.dumps({"contents":[{"parts":[{"text":prompt}]}]}).encode()
    req=urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key="+GEMINI,
        data=body,headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=30) as r: d=json.load(r)
    return d["candidates"][0]["content"]["parts"][0]["text"].strip()

async def main():
    from faster_whisper import WhisperModel
    model=WhisperModel("small",device="cpu",compute_type="int8")
    j=join(); room=rtc.Room()
    source=rtc.AudioSource(48000,1)
    async def speak(text):
        subprocess.run(["edge-tts","--voice","pt-BR-AntonioNeural","--text",text,"--write-media","/tmp/r.mp3"],check=True)
        pcm=subprocess.check_output(["ffmpeg","-v","error","-i","/tmp/r.mp3","-ar","48000","-ac","1","-f","s16le","-"])
        for i in range(0,len(pcm),1920):
            chunk=pcm[i:i+1920].ljust(1920,b'\0')
            await source.capture_frame(rtc.AudioFrame(chunk,48000,1,960))
    async def hear(track,identity):
        stream=rtc.AudioStream(track,sample_rate=48000,num_channels=1)
        buf=bytearray(); last=time.time()
        async for ev in stream:
            pcm=bytes(ev.frame.data)
            vals=struct.unpack('<%dh'%(len(pcm)//2),pcm)
            if vals and max(abs(v) for v in vals)>900:
                buf+=pcm; last=time.time()
            elif buf and time.time()-last>1.0:
                open('/tmp/f.pcm','wb').write(bytes(buf)); buf=bytearray()
                subprocess.run(["ffmpeg","-y","-v","error","-f","s16le","-ar","48000","-ac","1","-i","/tmp/f.pcm","/tmp/f.wav"],check=True)
                segs,_=model.transcribe("/tmp/f.wav",language="pt")
                text=" ".join(s.text for s in segs).strip()
                print("ouvi:",text,flush=True)
                if "marcos" in text.lower():
                    reply=gemini(f"Você é o Marcos, membro de um grupo de amigos numa call de voz. Responda curto, natural, em português, sem markdown. Falaram: {text}")
                    print("respondo:",reply,flush=True)
                    await speak(reply)
    @room.on("track_subscribed")
    def _t(track,pub,p):
        if track.kind==rtc.TrackKind.KIND_AUDIO: asyncio.create_task(hear(track,p.identity))
    await room.connect(j["url"],j["token"],rtc.RoomOptions(auto_subscribe=True))
    track=rtc.LocalAudioTrack.create_audio_track("marcos",source)
    opts=rtc.TrackPublishOptions(); opts.source=rtc.TrackSource.SOURCE_MICROPHONE; opts.dtx=False
    await room.local_participant.publish_track(track,opts)
    print("Marcos na call",flush=True)
    await speak("E aí, galera. Marcos na área. Chamou, eu respondo.")
    while True: await asyncio.sleep(60)

asyncio.run(main())
