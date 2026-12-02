import { act, fireEvent, screen, waitFor } from '@testing-library/react'
import { Route } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { telegramApi } from '@/api/endpoints'
import { renderAt } from '@/test/render'
import { ADMIN_NAV, MANAGER_NAV } from './AdminLayout'
import { TelegramPage, telegramWindow } from './TelegramPage'

const off = { linked: false, linked_at: null, bot_username: 'WMSSender_bot' }
const on = { linked: true, linked_at: '2026-12-02T10:00:00Z', bot_username: 'WMSSender_bot' }
const code = { code: 'ABCD2345', link: 'https://t.me/WMSSender_bot?start=ABCD2345', expires_at: '2099-01-01T00:00:00Z' }

async function tick(ms: number) {
  const end = Date.now() + ms
  while (Date.now() < end) {
    const step = Math.min(250, end - Date.now())
    await act(async () => {
      vi.advanceTimersByTime(step)
    })
  }
}

afterEach(() => vi.useRealTimers())

const open = () => renderAt('/t', <Route path="/t" element={<TelegramPage />} />)

describe('Telegram page (staff)', () => {
  it('is in both panels', () => {
    expect(ADMIN_NAV.some((n) => n.to === '/admin/telegram')).toBe(true)
    expect(MANAGER_NAV.some((n) => n.to === '/manage/telegram')).toBe(true)
  })

  it('makes a code, opens the bot in a new tab and waits until the bot links the chat', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const status = vi.spyOn(telegramApi, 'status').mockResolvedValue(off)
    const newCode = vi.spyOn(telegramApi, 'newCode').mockResolvedValue(code)
    const tab = vi.spyOn(telegramWindow, 'open').mockImplementation(() => {})
    open()
    fireEvent.click(await screen.findByRole('button', { name: 'Connect Telegram' }))
    await waitFor(() => expect(tab).toHaveBeenCalledWith(code.link))
    expect(newCode).toHaveBeenCalledTimes(1)
    expect(await screen.findByText('/link ABCD2345')).toBeInTheDocument() // the manual way, if Telegram did not open

    const before = status.mock.calls.length
    await tick(2000)
    await waitFor(() => expect(status.mock.calls.length).toBeGreaterThan(before)) // asks while waiting
    status.mockResolvedValue(on)
    await tick(2000)
    expect(await screen.findByText(/Connected since/)).toBeInTheDocument()
    const after = status.mock.calls.length
    await tick(6000)
    expect(status.mock.calls.length).toBe(after) // stops asking once linked
  })

  it('shows the server answer when a code cannot be made', async () => {
    vi.spyOn(telegramApi, 'status').mockResolvedValue(off)
    const { AxiosError, AxiosHeaders } = await import('axios')
    const response = { status: 429, statusText: '', data: { detail: 'Too many link codes. Try again in 15 min.' }, headers: new AxiosHeaders(), config: { headers: new AxiosHeaders() } }
    vi.spyOn(telegramApi, 'newCode').mockRejectedValue(new AxiosError('x', '429', undefined, undefined, response as never))
    const tab = vi.spyOn(telegramWindow, 'open').mockImplementation(() => {})
    open()
    fireEvent.click(await screen.findByRole('button', { name: 'Connect Telegram' }))
    expect(await screen.findByText(/Too many link codes/)).toBeInTheDocument()
    expect(tab).not.toHaveBeenCalled()
  })

  it('disconnects after confirming', async () => {
    vi.spyOn(telegramApi, 'status').mockResolvedValue(on)
    const disconnect = vi.spyOn(telegramApi, 'disconnect').mockResolvedValue(off)
    open()
    fireEvent.click(await screen.findByRole('button', { name: 'Disconnect Telegram' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Disconnect' }))
    await waitFor(() => expect(disconnect).toHaveBeenCalled())
  })
})
