package es.delapuente.sofaplay;

import android.app.Activity;
import android.graphics.Color;
import android.graphics.BitmapFactory;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.StateListDrawable;
import android.os.Bundle;
import android.os.Handler;
import android.util.Base64;
import android.view.Gravity;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONArray;
import org.json.JSONObject;

public class MainActivity extends Activity {
    private final Handler ui = new Handler();
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private LinearLayout root; private TextView title, status, detail, scores; private ImageView qr;
    private Button start, language, quiz, reaction, color;
    private String lang="es", room, host, joinUrl="", game="";
    private boolean busy; private int epoch;
    private final Runnable tick=new Runnable(){public void run(){if(room!=null && !busy) request("/state", obj("room",room,"token",host)); ui.postDelayed(this,280);}};
    private String text(String es,String en){return "es".equals(lang)?es:en;}
    private static JSONObject obj(String... args){ JSONObject result=new JSONObject();try{for(int i=0;i<args.length;i+=2)result.put(args[i],args[i+1]);}catch(Exception e){throw new IllegalArgumentException(e);}return result; }
    private int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    @Override public void onCreate(Bundle b){super.onCreate(b);getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON); setup();}
    @Override protected void onStart(){super.onStart();ui.post(tick);}
    @Override protected void onStop(){ui.removeCallbacks(tick);super.onStop();}
    @Override protected void onDestroy(){worker.shutdownNow();super.onDestroy();}
    private GradientDrawable box(int color){GradientDrawable b=new GradientDrawable(); b.setColor(color);b.setCornerRadius(dp(10));return b;}
    private TextView label(int size, boolean bold){TextView v=new TextView(this);v.setTextColor(Color.WHITE);v.setTextSize(size);v.setGravity(Gravity.CENTER);if(bold)v.setTypeface(Typeface.DEFAULT,Typeface.BOLD);return v;}
    private Button button(){Button b=new Button(this);b.setAllCaps(false);b.setTextSize(17);b.setTextColor(Color.WHITE);b.setPadding(dp(20),dp(6),dp(20),dp(6));StateListDrawable state=new StateListDrawable();state.addState(new int[]{android.R.attr.state_focused},box(0xff176cbe));state.addState(new int[]{-android.R.attr.state_enabled},box(0xff252c39));state.addState(new int[]{},box(0xff343f56));b.setBackground(state);LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-2,dp(45));p.setMargins(0,dp(5),0,dp(5));root.addView(b,p);return b;}
    private void frame(){root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setGravity(Gravity.CENTER);root.setPadding(dp(24),dp(10),dp(24),dp(10));root.setBackgroundColor(0xff10182a);setContentView(root);title=label(37,true);root.addView(title);title.setText("Sofa Play");status=label(27,true);root.addView(status);detail=label(16,false);root.addView(detail);}
    private void setup(){epoch++;busy=false;room=null; frame();language=button();quiz=button();reaction=button();color=button();language.setOnClickListener(v->{lang=text("en","es");menuText();});quiz.setOnClickListener(v->request("/create",obj("lang",lang,"mode","quiz")));reaction.setOnClickListener(v->request("/create",obj("lang",lang,"mode","reaction")));color.setOnClickListener(v->request("/create",obj("lang",lang,"mode","color")));menuText();color.requestFocus();}
    private void menuText(){status.setText(text("Elige un juego","Choose a game"));language.setText(text("Idioma: Español  ·  English","Language: English  ·  Español"));quiz.setText(text("Preguntas","Trivia"));reaction.setText(text("Reflejos","Reaction race"));color.setText(text("Colores","Color match"));}
    private void roomScreen(JSONObject response){room=response.optString("room");host=response.optString("host");joinUrl=response.optString("url");frame();title.setText("Sofa Play  ·  "+room);qr=new ImageView(this);byte[] bytes=Base64.decode(response.optString("qr"),Base64.DEFAULT);qr.setImageBitmap(BitmapFactory.decodeByteArray(bytes,0,bytes.length));qr.setContentDescription(text("Escanea para entrar","Scan to join"));root.addView(qr,new LinearLayout.LayoutParams(dp(145),dp(145)));scores=label(17,true);root.addView(scores);start=button();start.setText(text("Empezar ronda","Start round"));start.setEnabled(false);start.setOnClickListener(v->request("/start",obj("room",room,"token",host)));status.setText(text("Escanea para entrar","Scan to join"));detail.setText(joinUrl);}
    private void render(JSONObject s){game=s.optString("mode");String phase=s.optString("phase");boolean isLobby="lobby".equals(phase);qr.setVisibility(isLobby?ImageView.VISIBLE:ImageView.GONE);JSONArray ps=s.optJSONArray("players");StringBuilder board=new StringBuilder();for(int i=0;ps!=null&&i<ps.length();i++){JSONObject p=ps.optJSONObject(i);if(i>0)board.append("    ");board.append(p.optString("name")).append("  ").append(p.optInt("score"));}scores.setText(board.toString());boolean enable=ps!=null&&ps.length()>=2&&(isLobby||"done".equals(phase));boolean wasEnabled=start.isEnabled();start.setEnabled(enable);if(enable&&!wasEnabled)start.requestFocus();root.setBackgroundColor("open".equals(phase)&&"reaction".equals(game)?0xff126640:0xff10182a);detail.setText("");
        switch(phase){
            case "lobby":status.setText(text("Escanea para entrar","Scan to join"));detail.setText(joinUrl+"\n"+text("Se necesitan dos jugadores","Two players needed"));break;
            case "wait":status.setText(text("Espera…","Wait…"));break;
            case "open":case "answer":
                if("reaction".equals(game)){status.setText(text("¡Ahora!","Now!"));break;}
                if("color".equals(game)){int n=s.optInt("color",-1);int[] palette={0xffa71738,0xff155caf,0xff765600,0xff106749};JSONArray names=s.optJSONArray("answers");status.setText(n>=0&&n<palette.length&&names!=null?names.optString(n):s.optString("question"));if(n>=0&&n<palette.length)root.setBackgroundColor(palette[n]);break;}
                status.setText(s.optString("question"));JSONArray a=s.optJSONArray("answers");StringBuilder line=new StringBuilder();for(int i=0;a!=null&&i<a.length();i++){if(i>0)line.append("    ·    ");line.append(i+1).append("  ").append(a.optString(i));}if("answer".equals(phase))line.append("\n").append(s.optString("winner")).append(text(" está respondiendo"," is answering"));detail.setText(line.toString());break;
            case "done":String outcome=s.optString("result");status.setText("early".equals(outcome)?text("¡Demasiado pronto!","Too early!"):"wrong".equals(outcome)?text("Respuesta incorrecta","Incorrect answer"):text("Punto para ","Point for ")+s.optString("winner"));break;
            default: break;
        }
    }
    private JSONObject call(String path,JSONObject request) throws Exception {HttpURLConnection c=(HttpURLConnection)new URL(BuildTarget.ORIGIN+path).openConnection();try{c.setConnectTimeout(2000);c.setReadTimeout(2500);c.setRequestMethod("POST");c.setDoOutput(true);c.setRequestProperty("Content-Type","application/json");try(OutputStream s=c.getOutputStream()){s.write(request.toString().getBytes(StandardCharsets.UTF_8));}try(InputStream s=c.getInputStream()){ByteArrayOutputStream b=new ByteArrayOutputStream();byte[] buffer=new byte[4096];int n;while((n=s.read(buffer))!=-1){if(b.size()+n>100000)throw new IllegalStateException("response too large");b.write(buffer,0,n);}return new JSONObject(b.toString("UTF-8"));}}finally{c.disconnect();}}
    private void request(String path,JSONObject request){if(busy)return;busy=true;int version=epoch;worker.submit(()->{try{JSONObject response=call(path,request);ui.post(()->{if(version!=epoch)return;busy=false;if("/create".equals(path))roomScreen(response);else render(response);});}catch(Exception e){ui.post(()->{if(version!=epoch)return;busy=false;detail.setText(text("No se pudo contactar con el servidor","Could not reach the server"));});}});}
    @Override public void onBackPressed(){if(room!=null || busy){setup();}else super.onBackPressed();}
}
