import { useState, type FormEvent } from 'react'
import { ApiError } from '../api/client'
import { updateMe } from '../api/endpoints'
import { useAuth } from '../auth/AuthContext'
import { FormError, FormField, SubmitButton } from './FormField'
import { Modal, SuccessMessage } from './Modal'

export function EditProfileDialog({ onClose }: { onClose(): void }) {
  const { user, setUser } = useAuth()
  const [displayName, setDisplayName] = useState(user?.displayName ?? '')
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState(false)
  const [pending, setPending] = useState(false)

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setPending(true)
    try {
      setUser(await updateMe({ displayName: displayName.trim() }))
      setDone(true)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not reach the server')
    } finally {
      setPending(false)
    }
  }

  return (
    <Modal title="Edit profile" onClose={onClose}>
      {done ? (
        <SuccessMessage text="Your profile has been updated." onClose={onClose} />
      ) : (
        <form onSubmit={onSubmit} className="space-y-4">
          <FormField label="Display name" name="displayName" required maxLength={100} autoFocus
            value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
          <p className="text-sm text-slate-500">Email: <span className="font-medium text-slate-700">{user?.email}</span></p>
          <FormError message={error} />
          <SubmitButton pending={pending}>Save</SubmitButton>
        </form>
      )}
    </Modal>
  )
}
