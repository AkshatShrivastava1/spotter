import { useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { Text } from 'react-native';

import { Button, Card, Chips, ErrorText, Field, Label, Screen } from '@/components/ui';
import { api, changePassword, deleteAccount, getApiUrl, logout, logoutEverywhere, setApiUrl } from '@/lib/api';
import { type } from '@/lib/theme';

type Me = {
  name: string; coach_tone: string; home_foods: string[]; target_kcal: number; target_protein_g: number;
  target_water_ml: number; target_steps: number; goal: string; age_band: string; email: string | null;
};

export default function Settings() {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [foods, setFoods] = useState('');
  const [url, setUrl] = useState(getApiUrl());
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [changing, setChanging] = useState(false);
  const [currentPw, setCurrentPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [pwBusy, setPwBusy] = useState(false);
  const [pwError, setPwError] = useState<string | null>(null);
  const [pwMsg, setPwMsg] = useState<string | null>(null);

  useEffect(() => {
    api.get<Me>('/users/me').then((m) => { setMe(m); setFoods(m.home_foods.join(', ')); }).catch((e) => setError(e.message));
  }, []);

  async function save(patch: Record<string, unknown>) {
    try {
      setError(null);
      const m = await api.patch<Me>('/users/me', patch);
      setMe(m);
      setMsg('Saved.');
    } catch (e: any) {
      setError(e.message);
    }
  }

  function closePasswordForm() {
    setChanging(false); setCurrentPw(''); setNewPw(''); setPwError(null);
  }

  async function confirmPasswordChange() {
    try {
      setPwError(null);
      setPwBusy(true);
      await changePassword(currentPw, newPw);
      closePasswordForm();
      setPwMsg('Password changed. Other devices have been signed out.');
    } catch (e: any) {
      setPwError(e.message);
    } finally {
      setPwBusy(false);
    }
  }

  async function confirmDelete() {
    try {
      setDeleteError(null);
      setBusy(true);
      await deleteAccount(password);
      router.replace('/login');
    } catch (e: any) {
      setDeleteError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen>
      {me?.email ? <Text style={type.small}>Signed in as {me.email}</Text> : null}
      <Card>
        <Label>Server</Label>
        <Field value={url} onChangeText={setUrl} autoCapitalize="none" />
        <Button title="Save server URL" variant="ghost" onPress={async () => { await setApiUrl(url); setMsg('Server updated.'); }} />
      </Card>
      {me && (
        <>
          {me.age_band !== 'child' && <Card>
            <Label>Coach intensity</Label>
            <Chips value={me.coach_tone} onChange={(v) => save({ coach_tone: v })}
              options={[{ value: 'gentle', label: 'Gentle' }, { value: 'firm', label: 'Firm' },
                ...(me.age_band === 'teen' ? [] : [{ value: 'drill', label: 'Drill sergeant' }])]} />
          </Card>}
          {(me.age_band === 'adult' || me.age_band === 'senior') && <Card>
            <Label>Goal</Label>
            <Chips value={me.goal} onChange={(v) => save({ goal: v, recompute_targets: true })}
              options={[{ value: 'lose', label: 'Lose fat' }, { value: 'maintain', label: 'Maintain' }, { value: 'gain', label: 'Build muscle' }]} />
            <Text style={type.small}>
              Targets: {me.target_kcal} kcal · {me.target_protein_g} g protein · {me.target_water_ml} ml water · {me.target_steps} steps
            </Text>
          </Card>}
          <Card>
            <Field label="Home staples" value={foods} onChangeText={setFoods} multiline />
            <Button title="Save foods" variant="ghost"
              onPress={() => save({ home_foods: foods.split(',').map((s) => s.trim()).filter(Boolean) })} />
          </Card>
        </>
      )}
      {msg && <Text style={type.small}>{msg}</Text>}
      <ErrorText error={error} />
      {me?.email ? <Card>
        <Label>Password</Label>
        {!changing ? (
          <Button title="Change password" variant="ghost" onPress={() => { setChanging(true); setPwMsg(null); }} />
        ) : (
          <>
            <Field label="Current password" value={currentPw} onChangeText={setCurrentPw}
              secureTextEntry autoCapitalize="none" />
            <Field label="New password (at least 8 characters)" value={newPw} onChangeText={setNewPw}
              secureTextEntry autoCapitalize="none" />
            <ErrorText error={pwError} />
            <Button title="Save new password" loading={pwBusy} disabled={!currentPw || newPw.length < 8 || pwBusy}
              onPress={confirmPasswordChange} />
            <Button title="Cancel" variant="ghost" onPress={closePasswordForm} />
          </>
        )}
        {pwMsg && <Text style={type.small}>{pwMsg}</Text>}
      </Card> : null}
      <Button title="Log out" variant="danger" onPress={async () => { await logout(); router.replace('/login'); }} />
      {me?.email ? <Button title="Log out of all devices" variant="ghost" onPress={async () => {
        try { setError(null); await logoutEverywhere(); router.replace('/login'); } catch (e: any) { setError(e.message); }
      }} /> : null}
      <Card>
        <Label>Delete account</Label>
        {!deleting ? (
          <Button title="Delete my account" variant="ghost" onPress={() => { setDeleting(true); setDeleteError(null); }} />
        ) : (
          <>
            <Text style={type.small}>
              This permanently erases your account, meals, workouts, check-ins and progress photos. It can't be undone.
            </Text>
            <Field label="Enter your password to confirm" value={password} onChangeText={setPassword}
              secureTextEntry autoCapitalize="none" />
            <ErrorText error={deleteError} />
            <Button title="Permanently delete" variant="danger" loading={busy} disabled={!password || busy}
              onPress={confirmDelete} />
            <Button title="Cancel" variant="ghost" onPress={() => { setDeleting(false); setPassword(''); setDeleteError(null); }} />
          </>
        )}
      </Card>
    </Screen>
  );
}
