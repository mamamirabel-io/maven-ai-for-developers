import { useEffect, useMemo, useRef, useState } from 'react'
import { Room, RoomEvent, Track } from 'livekit-client'
import { IconMicrophone, IconPlayerPlay, IconPlayerStop } from '@tabler/icons-react'

import { createLiveKitConnection } from '@/lib/ai-service'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'

type VoiceState = 'idle' | 'connecting' | 'listening' | 'thinking' | 'speaking' | 'error'

function stateLabel(state: VoiceState): string {
  if (state === 'idle') return 'Not connected'
  if (state === 'connecting') return 'Connecting'
  if (state === 'listening') return 'Listening'
  if (state === 'thinking') return 'Thinking'
  if (state === 'speaking') return 'Speaking'
  return 'Connection error'
}

export default function VoiceGamePage() {
  const roomRef = useRef<Room | null>(null)
  const remoteAudioElementsRef = useRef(new Map<string, HTMLAudioElement>())

  const [voiceState, setVoiceState] = useState<VoiceState>('idle')
  const [errorMessage, setErrorMessage] = useState<string>('')
  const [isConnected, setIsConnected] = useState(false)
  const [micGranted, setMicGranted] = useState(false)
  const [localAudioPublished, setLocalAudioPublished] = useState(false)

  const indicatorClass = useMemo(() => {
    if (voiceState === 'speaking') return 'bg-emerald-100 text-emerald-700 border-emerald-300'
    if (voiceState === 'listening') return 'bg-blue-100 text-blue-700 border-blue-300'
    if (voiceState === 'thinking') return 'bg-amber-100 text-amber-700 border-amber-300'
    if (voiceState === 'error') return 'bg-destructive/10 text-destructive border-destructive/30'
    return 'bg-muted text-muted-foreground border-border'
  }, [voiceState])

  const cleanupRoom = async () => {
    const room = roomRef.current
    if (!room) return

    remoteAudioElementsRef.current.forEach((audioElement) => {
      audioElement.pause()
      audioElement.srcObject = null
      audioElement.remove()
    })
    remoteAudioElementsRef.current.clear()

    await room.disconnect()
    roomRef.current = null
    setLocalAudioPublished(false)
  }

  const startGame = async () => {
    try {
      setErrorMessage('')
      setVoiceState('connecting')

      const tempStream = await navigator.mediaDevices.getUserMedia({ audio: true })
      tempStream.getTracks().forEach((track) => track.stop())
      setMicGranted(true)

      const connection = await createLiveKitConnection()
      const room = new Room()
      roomRef.current = room

      room.on(RoomEvent.Connected, () => {
        setIsConnected(true)
        setVoiceState('thinking')
      })

      room.on(RoomEvent.Disconnected, () => {
        setIsConnected(false)
        setVoiceState('idle')
      })

      room.on(RoomEvent.ActiveSpeakersChanged, (speakers) => {
        const isAgentSpeaking = speakers.some((speaker) => !speaker.isLocal)
        const isUserSpeaking = speakers.some((speaker) => speaker.isLocal)

        if (isAgentSpeaking) {
          setVoiceState('speaking')
          return
        }

        if (isUserSpeaking) {
          setVoiceState('listening')
          return
        }

        if (room.state === 'connected') {
          setVoiceState('thinking')
        }
      })

      room.on(RoomEvent.TrackSubscribed, (track, _publication, participant) => {
        if (track.kind !== Track.Kind.Audio) {
          return
        }

        if (!track.sid) {
          return
        }

        const audioElement = track.attach() as HTMLAudioElement
        audioElement.autoplay = true
        void audioElement.play().catch(() => undefined)
        audioElement.dataset.participantSid = participant.sid
        remoteAudioElementsRef.current.set(track.sid, audioElement)
        document.body.appendChild(audioElement)
      })

      room.on(RoomEvent.LocalTrackPublished, (publication) => {
        if (publication.kind === Track.Kind.Audio) {
          setLocalAudioPublished(true)
        }
      })

      room.on(RoomEvent.LocalTrackUnpublished, (publication) => {
        if (publication.kind === Track.Kind.Audio) {
          setLocalAudioPublished(false)
        }
      })

      room.on(RoomEvent.TrackUnsubscribed, (track) => {
        if (!track.sid) {
          return
        }

        const audioElement = remoteAudioElementsRef.current.get(track.sid)
        if (!audioElement) return

        track.detach(audioElement)
        audioElement.remove()
        remoteAudioElementsRef.current.delete(track.sid)
      })

      await room.connect(connection.server_url, connection.participant_token)
      await room.startAudio()
      await room.localParticipant.setMicrophoneEnabled(true)
      setVoiceState('listening')
    } catch (error) {
      setVoiceState('error')
      setMicGranted(false)
      setErrorMessage(error instanceof Error ? error.message : 'Unable to start voice game')
      await cleanupRoom()
    }
  }

  const stopGame = async () => {
    await cleanupRoom()
    setIsConnected(false)
    setMicGranted(false)
    setVoiceState('idle')
  }

  useEffect(() => {
    return () => {
      void cleanupRoom()
    }
  }, [])

  return (
    <div className="container mx-auto py-8">
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <IconMicrophone className="size-5" />
            Voice Game
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm text-muted-foreground">
            Press Start Game to connect to your LiveKit voice session and practice translation by speaking.
          </p>

          <div className={`inline-flex rounded-md border px-3 py-1 text-sm font-medium ${indicatorClass}`}>
            Agent State: {stateLabel(voiceState)}
          </div>

          <p className="text-xs text-muted-foreground">
            Mic permission: {micGranted ? 'granted' : 'not granted'} · Local mic track: {localAudioPublished ? 'publishing' : 'not publishing'}
          </p>

          <div className="flex gap-2">
            <Button onClick={startGame} disabled={isConnected || voiceState === 'connecting'}>
              <IconPlayerPlay className="mr-2 size-4" />
              Start Game
            </Button>
            <Button variant="outline" onClick={stopGame} disabled={!isConnected}>
              <IconPlayerStop className="mr-2 size-4" />
              Stop
            </Button>
          </div>

          {errorMessage ? <p className="text-sm text-destructive">{errorMessage}</p> : null}
        </CardContent>
      </Card>
    </div>
  )
}
