import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from pioneer_director.movie_player import MoviePlayer


class MoviePlayerTests(unittest.TestCase):
    def test_integer_request_id_and_event_handling(self):
        player = MoviePlayer()
        player.path = Mock(spec=Path)
        player.path.is_socket.return_value = True
        player.process = Mock()
        player.process.poll.return_value = None
        connection = Mock()
        # A MagicMock supplies context manager methods for the socket.
        from unittest.mock import MagicMock
        context = MagicMock()
        context.__enter__.return_value = connection
        def receive(_size):
            request = json.loads(connection.sendall.call_args.args[0])
            self.assertIs(type(request["request_id"]), int)
            self.assertEqual(request["command"], ["get_property", "time-pos"])
            return (json.dumps({"event": "pause"}) + "\n" +
                    json.dumps({"request_id": request["request_id"], "error": "success",
                                "data": 12.345}) + "\n").encode()
        connection.recv.side_effect = receive
        with patch("pioneer_director.movie_player.socket.socket", return_value=context):
            self.assertEqual(player.position(), 12345)
