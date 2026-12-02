import TelegramIcon from '@mui/icons-material/Telegram'
import { Alert, Box, Button, Card, CardContent, Stack, Typography } from '@mui/material'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { errorMessage } from '@/api/client'
import { t } from '@/i18n'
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
      notify.success(t('Telegram connected'))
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
      notify.success(t('Telegram disconnected'))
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
        title={t('Telegram')}
        subtitle={t('Connect your own Telegram: your sign in codes will come there instead of the shared channel.')}
      />
      <QueryState isLoading={status.isLoading} error={status.error}>
        {status.data && (
          <Card sx={{ maxWidth: 640 }}>
            <CardContent>
              <Stack spacing={2}>
                {linked ? (
                  <>
                    <Alert severity="success" icon={<TelegramIcon />}>
                      {status.data.linked_at
                        ? t('Connected since {0}. Your sign in codes come to your Telegram (@{1}).',
                            formatDateTime(status.data.linked_at), status.data.bot_username)
                        : t('Connected. Your sign in codes come to your Telegram (@{0}).', status.data.bot_username)}
                    </Alert>
                    <Button color="error" disabled={busy} onClick={() => setConfirmOff(true)} sx={{ alignSelf: 'flex-start' }}>
                      {t('Disconnect Telegram')}
                    </Button>
                  </>
                ) : (
                  <>
                    <Typography>
                      {t('Press the button: Telegram opens the bot @{0}. Press Start there and this page shows "Connected".',
                        status.data.bot_username)}
                    </Typography>
                    {error && <Alert severity="error">{error}</Alert>}
                    <Button variant="contained" startIcon={<TelegramIcon />} disabled={busy} onClick={connect} sx={{ alignSelf: 'flex-start' }}>
                      {t('Connect Telegram')}
                    </Button>
                    {pending && (
                      <Alert severity="info" icon={false}>
                        <Stack spacing={1}>
                          <Typography>
                            {t('Waiting for the bot… If Telegram did not open, send this message to @{0}:',
                              status.data.bot_username)}{' '}
                            <a href={pending.link} target="_blank" rel="noopener noreferrer">
                              {t('Open @{0}', status.data.bot_username)}
                            </a>
                          </Typography>
                          <Box component="code" sx={{ fontSize: 20, fontWeight: 700, letterSpacing: 2 }}>
                            /link {pending.code}
                          </Box>
                          <Typography variant="body2" color="text.secondary">
                            {t('The code works once, until {0}.', formatDateTime(pending.expires_at))}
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
        title={t('Disconnect Telegram?')}
        text={t('Your sign in codes will go to the shared channel again. You can connect it later.')}
        confirmLabel={t('Disconnect')}
        color="error"
        loading={busy}
        onConfirm={disconnect}
        onClose={() => setConfirmOff(false)}
      />
    </>
  )
}
