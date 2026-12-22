-- Shotgrab as a normal Mac app: starts the local server in the background, opens the browser,
-- and stops the server when you Quit from the Dock.
property envPath : "export PATH=/opt/homebrew/bin:/usr/local/bin:\"$HOME/Library/Application Support/Shotgrab/bin\":/usr/bin:/bin:$PATH; "
property appURL : "http://127.0.0.1:8765/"
property serverPID : ""

on isUp()
	try
		do shell script "curl -sf " & appURL & "api/health >/dev/null"
		return true
	on error
		return false
	end try
end isUp

on run
	set serverPID to ""
	if isUp() then
		open location appURL
		return
	end if
	set res to quoted form of (POSIX path of (path to me) & "Contents/Resources")

	-- Python comes with Apple's free developer tools; a fresh Mac offers them in its own install box.
	try
		do shell script envPath & "python3 -c 'import sys'"
	on error
		try
			do shell script "xcode-select --install"
		end try
		display dialog "One-time setup: your Mac will now ask to install Apple's free developer tools." & return & return & "Click Install in that box and wait for it to finish (about 5 minutes), then open Shotgrab again." buttons {"OK"} default button 1
		quit
		return
	end try

	set need to do shell script envPath & "for t in ffmpeg ffprobe yt-dlp; do command -v $t >/dev/null || printf '%s ' $t; done; true"
	if need is not "" then
		display dialog "One-time setup: Shotgrab needs to download its free video tools (about 170 MB)." & return & return & "Click Download, then wait a minute or two. Shotgrab opens by itself when it's done." buttons {"Cancel", "Download"} default button 2
		try
			with timeout of 1800 seconds
				do shell script envPath & "bash " & res & "/get-tools.sh"
			end timeout
		on error e
			display dialog "The download didn't finish. Check your internet connection and open Shotgrab again." & return & return & e buttons {"OK"} default button 1 with icon stop
			quit
			return
		end try
	end if

	-- YouTube and Instagram change often: refresh yt-dlp at most once a week, in the background.
	do shell script envPath & "S=$HOME/Library/Caches/Shotgrab/.ytdlp-updated; mkdir -p \"$(dirname \"$S\")\"; " & ¬
		"if [ ! -f \"$S\" ] || [ -n \"$(find \"$S\" -mtime +6)\" ]; then (yt-dlp -U || brew upgrade yt-dlp; touch \"$S\") >/dev/null 2>&1 & fi"

	set serverPID to do shell script envPath & "cd " & res & "; nohup python3 server.py --no-browser > \"$HOME/Library/Logs/Shotgrab.log\" 2>&1 < /dev/null & echo $!"

	repeat 40 times
		if isUp() then exit repeat
		delay 0.25
	end repeat
	if isUp() then
		open location appURL
	else
		display dialog "Shotgrab could not start. Details are in ~/Library/Logs/Shotgrab.log" buttons {"OK"} default button 1 with icon stop
		quit
	end if
end run

-- Clicking the Dock icon again reopens the page.
on reopen
	open location appURL
end reopen

on quit
	if serverPID is not "" then
		try
			do shell script "kill " & serverPID
		end try
	end if
	continue quit
end quit
