# BitLocker: protect the disk of every main PC (and every backup USB drive)

**Why.** SmartBiz seals salaries, IBANs and backup files (see `data-protection.md`), but the rest of the database,
the attachments folder and the program's own logs sit on the PC's disk as ordinary files. If the PC or its disk is
stolen, BitLocker is what makes all of it unreadable. It is built into Windows 10/11 **Pro**, free, and has almost
no speed cost on a modern PC.

**Who does it.** Whoever sets up the main PC, once, with an administrator account. About 10 minutes.

## A. The main PC's disk

1. Check the edition: Settings → System → About → *Windows specifications*. It must say **Pro**, Enterprise or
   Education. **Home** has only a simpler "Device encryption" (step 6). Upgrading the PC to Pro is a small
   one-off cost and gives the full BitLocker.
2. Open **Control Panel → System and Security → BitLocker Drive Encryption** (or press Start and type *BitLocker*).
3. Next to **C:** choose **Turn on BitLocker**. If Windows says the PC "can't use a TPM", go to step 7.
4. **Back up the recovery key. This is the important step.** Choose *Save to a file* (put it on a USB stick that
   is **not** the backup stick) **and** *Print the recovery key*. Keep the printout with the SmartBiz recovery key
   (see `data-protection.md`) in the same safe place, away from the PC. Do **not** save it only on the PC itself.
5. Choose **Encrypt used disk space only** for a new PC, or **Encrypt entire drive** for a PC already in use.
   Choose **New encryption mode**. Restart when asked. Encryption continues in the background; the PC can be used.
6. *Windows Home:* Settings → Privacy & security → **Device encryption** → On (needs a Microsoft account, which
   stores the recovery key online: also print it).
7. *No TPM:* press Win+R, run `gpedit.msc` → Computer Configuration → Administrative Templates → Windows
   Components → BitLocker Drive Encryption → Operating System Drives → *Require additional authentication at
   startup* → Enabled, tick *Allow BitLocker without a compatible TPM*. Then repeat step 3; Windows will ask for a
   password at every start-up. Choose a long one and write it in the same safe place.

**Check it worked.** Open a command prompt as administrator and run `manage-bde -status C:`. You should see
*Percentage Encrypted: 100%* (it may take a while) and *Protection Status: Protection On*.

## B. The backup USB drive (or NAS folder)

SmartBiz already seals each backup file once data protection is on, so a lost stick shows only scrambled files.
BitLocker on the stick is a second lock, and it also covers anything else you copy there.

1. Plug in the stick, open File Explorer, right-click it → **Turn on BitLocker**.
2. Choose **Use a password to unlock the drive** (a long one; write it in the safe place).
3. Save/print the recovery key as in A4. Choose *Encrypt entire drive* and *Compatible mode* (the stick may be
   used on other PCs).
4. In SmartBiz: Settings → This PC → Backups → choose the stick as the backup folder. Unlock the stick (enter the
   password) whenever you plug it in.

A NAS: turn on volume encryption in the NAS's own settings, and keep its share private to the main PC.

## C. Every month, 2 minutes

- Plug in the backup stick and confirm the newest backup is there (Settings → This PC → Backups).
- Check that the printed recovery keys (Windows and SmartBiz) are still in the safe.
- After a motherboard change or BIOS update, have the BitLocker recovery key ready: Windows may ask for it.

## D. What BitLocker does not do

It protects a PC that is **off or stolen**. While Windows is running and someone is signed in, the files are
readable by that person. So also: a Windows password on every account, automatic screen lock after 5 minutes, and
no shared Windows accounts on the main PC.
