import TelegramIcon from '@mui/icons-material/Telegram'
import { Alert, Box, Button, Card, CardContent, Stack, Typography } from '@mui/material'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { errorMessage } from '@/api/client'
import { telegramApi } from '@/api/endpoints'
import type { TelegramLinkCode } from '@/api/types'
import { ConfirmDialog, PageHeader, QueryState } from '@/components/common'
import { useNotify } from '@/components/Notify'
import { formatDateTime } from '@/format'

/** While a code is shown: ask the server whether the bot has linked the chat (stops when linked or expired). */
export const LINK_CHECK_MS = 2000

/** Opens the bot in a new tab (the Telegram app or web), with the code in /start. */
export const telegramWindow = { open: (url: string): void => void window.open(url, '_blank', 'noopener') }

/**
 * Connect my own Telegram (Admin, Manager). The person is already fully signed in here, so a stolen password
 * alone cannot link a stranger's chat. After linking, my sign in codes come to my Telegram.
 */
export function TelegramPage() {
  const queryClient = useQueryClient()
  const notify = useNotify()
  const [pending, setPending] = useState<TelegramLinkCode | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [confirmOff, setConfirmOff] = useState(false)
  const status = useQuery({
    queryKey: ['me', 'telegram'],
    queryFn: telegramApi.status,
    refetchInterval: (q) =>
      pending && !q.state.data?.linked && new Date(pending.expires_at).getTime() > Date.now() ? LINK_CHECK_MS : false,
  })
  const linked = status.data?.linked ?? false

  useEffect(() => {
    if (linked && pending) {
      setPending(null)
      notify.success('Telegram connected')
    }
  }, [linked, pending, notify])

  const connect = async () => {
    setBusy(true)
    setError(null)
    try {
      const code = await telegramApi.newCode()
      setPending(code)
      telegramWindow.open(code.link)
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  const disconnect = async () => {
    setBusy(true)
    try {
      await telegramApi.disconnect()
      notify.success('Telegram disconnected')
      setConfirmOff(false)
      queryClient.invalidateQueries({ queryKey: ['me', 'telegram'] })
    } catch (e) {
      notify.error(e)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <PageHeader
        title="Telegram"
        subtitle="Connect your own Telegram: your sign in codes will come there instead of the shared channel."
      />
      <QueryState isLoading={status.isLoading} error={status.error}>
        {status.data && (
          <Card sx={{ maxWidth: 640 }}>
            <CardContent>
              <Stack spacing={2}>
                {linked ? (
                  <>
                    <Alert severity="success" icon={<TelegramIcon />}>
                      Connected{status.data.linked_at ? ` since ${formatDateTime(status.data.linked_at)}` : ''}. Your
                      sign in codes come to your Telegram (@{status.data.bot_username}).
                    </Alert>
                    <Button color="error" disabled={busy} onClick={() => setConfirmOff(true)} sx={{ alignSelf: 'flex-start' }}>
                      Disconnect Telegram
                    </Button>
                  </>
                ) : (
                  <>
                    <Typography>
                      Press the button: Telegram opens the bot <b>@{status.data.bot_username}</b>. Press <b>Start</b>{' '}
                      there and this page shows "Connected".
                    </Typography>
                    {error && <Alert severity="error">{error}</Alert>}
                    <Button variant="contained" startIcon={<TelegramIcon />} disabled={busy} onClick={connect} sx={{ alignSelf: 'flex-start' }}>
                      Connect Telegram
                    </Button>
                    {pending && (
                      <Alert severity="info" icon={false}>
                        <Stack spacing={1}>
                          <Typography>
                            Waiting for the bot… If Telegram did not open,{' '}
                            <a href={pending.link} target="_blank" rel="noopener noreferrer">open @{status.data.bot_username}</a>{' '}
                            or send it this message:
                          </Typography>
                          <Box component="code" sx={{ fontSize: 20, fontWeight: 700, letterSpacing: 2 }}>
                            /link {pending.code}
                          </Box>
                          <Typography variant="body2" color="text.secondary">
                            The code works once, until {formatDateTime(pending.expires_at)}.
                          </Typography>
                        </Stack>
                      </Alert>
                    )}
                  </>
                )}
              </Stack>
            </CardContent>
          </Card>
        )}
      </QueryState>
      <ConfirmDialog
        open={confirmOff}
        title="Disconnect Telegram?"
        text="Your sign in codes will go to the shared channel again. You can connect it later."
        confirmLabel="Disconnect"
        color="error"
        loading={busy}
        onConfirm={disconnect}
        onClose={() => setConfirmOff(false)}
      />
    </>
  )
}
